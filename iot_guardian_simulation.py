#
# Проект "IoT-Страж" v0.4 (финальная рабочая версия)
#
# Это симулятор сети умного города.
# Идея в том, чтобы наглядно показать, как легко можно все повесить,
# если взломать кучу IoT-девайсов и заставить их спамить сервер (DDoS-атака).
# Но главная фича — это не сама атака, а наш фильтр "Страж".
# Это простая, но хитрая защита, которая анализирует не ЧТО шлют девайсы,
# а КАК они это делают, и на лету отрубает вредоносный трафик.
#
import pygame
import random
import time
import math
from dataclasses import dataclass

# --- Настройки ---
# n_p_i: normal_packet_interval
# h_p_i: hacked_packet_interval
# s_l_w_t: server_load_warn_threshold
# s_l_o_t: server_load_overload_threshold
# g_m_i: guardian_min_interval
# g_b_d: guardian_block_duration

screen_width = 1200
screen_height = 800
fps = 60

# Цвета. Надо бы вынести в отдельный конфиг, но и так сойдет.
color_white = (255, 255, 255)
color_background = (10, 20, 40)
color_device_normal = (0, 200, 100)
color_device_hacked = (255, 50, 50)
color_server_ok = (50, 200, 255)
color_server_warn = (255, 200, 50)
color_server_overload = (255, 0, 0)
color_packet = (200, 200, 255)
color_guardian_area = (50, 80, 150, 50)

# Устройства
device_count = 200
assert device_count > 0, "Нужно хотя бы одно устройство"
device_radius = 6
n_p_i = 2.0
h_p_i = 0.05
compromise_chance = 0.8

# Сервер
server_pos = (screen_width // 2, screen_height // 2)
server_size = (60, 60)
s_l_w_t = 150
s_l_o_t = 250

# IoT-Страж
guardian_radius = 150
g_m_i = 0.2
g_b_d = 5.0


# --- Хелперы и Датаклассы ---

# Простая функция для отрисовки текста
def draw_text(screen, text, font, color, center_pos):
    text_surf = font.render(text, True, color)
    text_rect = text_surf.get_rect(center=center_pos)
    screen.blit(text_surf, text_rect)

# Используем dataclass для пакета, потому что это просто контейнер с данными. Удобно.
@dataclass
class Packet:
    x: float
    y: float
    id: int
    vx: float = 0.0
    vy: float = 0.0
    radius: int = 3
    color: tuple = color_packet
    is_checked_by_guardian: bool = False # <-- ИСПРАВЛЕНИЕ!

    def __post_init__(self):
        # Рассчитываем вектор движения сразу после создания объекта.
        dx, dy = server_pos[0] - self.x, server_pos[1] - self.y
        dist = math.hypot(dx, dy)
        
        # Что если девайс создался прямо на сервере? Будет деление на ноль.
        try:
            speed = 4
            self.vx = (dx / dist) * speed
            self.vy = (dy / dist) * speed
        except ZeroDivisionError:
            # Если такое случилось, пакет просто никуда не полетит.
            self.vx = 0
            self.vy = 0

    def update(self):
        self.x += self.vx
        self.y += self.vy

    def is_at_server(self):
        return math.hypot(self.x - server_pos[0], self.y - server_pos[1]) < server_size[0] // 2

    def draw(self, screen):
        pygame.draw.circle(screen, self.color, (int(self.x), int(self.y)), self.radius)

# --- Основные классы ---

class Device:
    # Одно IoT-устройство
    def __init__(self, x, y, device_id):
        self.x = x
        self.y = y
        self.id = device_id
        self.radius = device_radius
        self.state = "normal"
        # даем каждому девайсу случайную "фазу", чтобы они не спамили все разом. Чисто для красоты.
        self.last_packet_time = time.time() + random.uniform(0, n_p_i)
        self.color = color_device_normal

    def update(self, current_time):
        interval = n_p_i if self.state == "normal" else h_p_i
        if current_time - self.last_packet_time > interval * random.uniform(0.8, 1.2):
            self.last_packet_time = current_time
            return Packet(x=self.x, y=self.y, id=self.id)
        return None

    def compromise(self):
        self.state = "hacked"
        self.color = color_device_hacked

    def heal(self):
        self.state = "normal"
        self.color = color_device_normal

    def draw(self, screen):
        pygame.draw.circle(screen, self.color, (self.x, self.y), self.radius)

class Server:
    # Центральный сервер. Его задача - падать под нагрузкой.
    def __init__(self):
        self.rect = pygame.Rect(
            server_pos[0] - server_size[0] // 2,
            server_pos[1] - server_size[1] // 2,
            server_size[0],
            server_size[1]
        )
        self.color = color_server_ok
        self.state = "ok"
        self.packet_timestamps = []

    def update(self, current_time):
        # Фильтруем список таймстемпов, чтобы остались только те, что за последнюю секунду.
        # Это дает нам текущую нагрузку в пакетах/сек.
        self.packet_timestamps = [t for t in self.packet_timestamps if current_time - t < 1]
        load = len(self.packet_timestamps)
        
        if load > s_l_o_t:
            self.state = "overloaded"
            self.color = color_server_overload
        elif load > s_l_w_t:
            self.state = "warning"
            self.color = color_server_warn
        else:
            self.state = "ok"
            self.color = color_server_ok

    def register_packet(self):
        self.packet_timestamps.append(time.time())

    def draw(self, screen):
        pygame.draw.rect(screen, self.color, self.rect, border_radius=5)
        pygame.draw.rect(screen, color_white, self.rect, width=2, border_radius=5)

class IoTGuardian:
    # Логика простая, но эффективная.
    def __init__(self):
        self.device_profiles = {}
        self.blocked_devices = {}

    def check_packet(self, packet, current_time):
        device_id = packet.id
        
        if device_id in self.blocked_devices and current_time < self.blocked_devices[device_id]:
            return False # отрубаем пакет, если девайс в бане

        if device_id not in self.device_profiles:
            self.device_profiles[device_id] = {'last_packet_time': 0, 'violations': 0}
        
        profile = self.device_profiles[device_id]
        time_since_last = current_time - profile['last_packet_time']
        
        if time_since_last < g_m_i:
            profile['violations'] += 1
            # FIXME: Логика блокировки слишком тупая. Если девайс будет хитро спамить
            # на грани фола, он никогда не заблокируется. Надо бы придумать что-то
            # с плавающим окном или средним значением. Но для демо и так сойдет.
            if profile['violations'] > 5:
                self.blocked_devices[device_id] = current_time + g_b_d
                profile['violations'] = 0 # обнуляем счетчик, чтоб не копился вечно
            return False # пакет-нарушитель
        else:
            profile['violations'] = max(0, profile['violations'] - 1)

        profile['last_packet_time'] = current_time
        return True # пакет хороший, пропускаем

    def reset(self):
        self.device_profiles.clear()
        self.blocked_devices.clear()

    def draw(self, screen):
        s = pygame.Surface((guardian_radius * 2, guardian_radius * 2), pygame.SRCALPHA)
        pygame.draw.circle(s, color_guardian_area, (guardian_radius, guardian_radius), guardian_radius)
        screen.blit(s, (server_pos[0] - guardian_radius, server_pos[1] - guardian_radius))

class Button:
    def __init__(self, x, y, width, height, text, color, hover_color):
        self.rect = pygame.Rect(x, y, width, height)
        self.text = text
        self.color = color
        self.hover_color = hover_color
        self.is_hovered = False

    def handle_event(self, event):
        if event.type == pygame.MOUSEMOTION:
            self.is_hovered = self.rect.collidepoint(event.pos)
        return event.type == pygame.MOUSEBUTTONDOWN and self.is_hovered

    def draw(self, screen, font):
        current_color = self.hover_color if self.is_hovered else self.color
        pygame.draw.rect(screen, current_color, self.rect, border_radius=8)
        draw_text(screen, self.text, font, color_white, self.rect.center)

class Simulation:
    """Главный класс"""
    def __init__(self):
        pygame.init()
        self.screen = pygame.display.set_mode((screen_width, screen_height))
        pygame.display.set_caption("Симуляция 'IoT-Страж'")
        self.clock = pygame.time.Clock()
        self.font = pygame.font.Font(None, 28)
        self.large_font = pygame.font.Font(None, 48)

        self.running_flag = True
        self.is_attack_mode = False
        self.is_guardian_active = False

        self.devices = self._create_devices()
        self.packets = []
        self.server = Server()
        self.guardian = IoTGuardian()
        self.stats = {'passed': 0, 'dropped': 0}

        # UI
        self.attack_button = Button(10, 10, 200, 40, "НАЧАТЬ АТАКУ", (200, 50, 50), (255, 80, 80))
        self.guardian_button = Button(220, 10, 260, 40, "АКТИВИРОВАТЬ СТРАЖА", (50, 150, 200), (80, 180, 230))
        self.reset_button = Button(screen_width - 110, 10, 100, 40, "СБРОС", (100, 100, 100), (130, 130, 130))

    def _create_devices(self):
        # Просто раскидываем девайсы по карте, но не слишком близко к центру
        devices = []
        for i in range(device_count):
            while True:
                x = random.randint(20, screen_width - 20)
                y = random.randint(70, screen_height - 20)
                if math.hypot(x - server_pos[0], y - server_pos[1]) > guardian_radius + 20:
                    break
            devices.append(Device(x, y, i))
        return devices

    def handle_events(self):
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running_flag = False

            if self.attack_button.handle_event(event):
                self.is_attack_mode = not self.is_attack_mode
                if self.is_attack_mode:
                    for device in self.devices:
                        if random.random() < compromise_chance:
                            device.compromise()
                    self.attack_button.text = "ОСТАНОВИТЬ АТАКУ"
                else:
                    for device in self.devices:
                        device.heal()
                    self.attack_button.text = "НАЧАТЬ АТАКУ"

            if self.guardian_button.handle_event(event):
                self.is_guardian_active = not self.is_guardian_active
                self.guardian_button.text = "ДЕАКТИВИРОВАТЬ СТРАЖА" if self.is_guardian_active else "АКТИВИРОВАТЬ СТРАЖА"
            
            if self.reset_button.handle_event(event):
                self.reset()
    
    # --- ИСПРАВЛЕННЫЙ БЛОК ЛОГИКИ ОБНОВЛЕНИЯ ПАКЕТОВ ---
    def update(self):
        current_time = time.time()
        
        # 1. Проходим по всем девайсам и смотрим, не пора ли им родить новый пакет
        for device in self.devices:
            new_packet = device.update(current_time)
            if new_packet:
                self.packets.append(new_packet)

        # 2. Этап Фильтрации и Доставки
        surviving_packets = []
        packets_to_server = []

        for packet in self.packets:
            packet.update() # Двигаем абсолютно все пакеты

            # Сначала проверяем, не долетел ли пакет до сервера
            if packet.is_at_server():
                packets_to_server.append(packet)
                continue # Если долетел, дальнейшие проверки не нужны

            # Если не долетел, проверяем его Стражем (если тот включен)
            if self.is_guardian_active:
                dist = math.hypot(packet.x - server_pos[0], packet.y - server_pos[1])
                
                # Если пакет уже проверен, просто оставляем его в покое
                if packet.is_checked_by_guardian:
                    surviving_packets.append(packet)
                    continue

                # Проверяем только пакеты внутри зоны, которые еще не были проверены
                if dist < guardian_radius:
                    if self.guardian.check_packet(packet, current_time):
                        packet.is_checked_by_guardian = True # Ставим "пропуск"
                        surviving_packets.append(packet)
                    else:
                        self.stats['dropped'] += 1 # Отбрасываем, в список не добавляем
                else:
                    surviving_packets.append(packet) # Еще не в зоне, оставляем
            else:
                surviving_packets.append(packet) # Страж выключен, все выживают

        # 3. Обновляем основной список пакетов и регистрируем доставленные
        self.packets = surviving_packets
        
        for _ in packets_to_server:
            self.server.register_packet()
            self.stats['passed'] += 1
            
        self.server.update(current_time)

    def draw(self):
        self.screen.fill(color_background)
        
        if self.is_guardian_active:
            self.guardian.draw(self.screen)

        for obj in self.devices + self.packets:
            obj.draw(self.screen)
        self.server.draw(self.screen)
        
        self.attack_button.draw(self.screen, self.font)
        self.guardian_button.draw(self.screen, self.font)
        self.reset_button.draw(self.screen, self.font)

        status_text = "РЕЖИМ АТАКИ" if self.is_attack_mode else "Нормальный режим"
        status_color = color_device_hacked if self.is_attack_mode else color_device_normal
        draw_text(self.screen, status_text, self.large_font, status_color, (screen_width // 2, 85))

        stats_texts = [
            f"Сервер: {self.server.state.upper()} ({len(self.server.packet_timestamps)} п/с)",
            f"Пакеты на сервере: {self.stats['passed']}",
            f"Отброшено Стражем: {self.stats['dropped']}"
        ]
        for i, text in enumerate(stats_texts):
            draw_text(self.screen, text, self.font, color_white, (screen_width // 2, 130 + i * 30))
        
        pygame.display.flip()

    def reset(self):
        # TODO: Сделать так, чтобы девайсы не сбрасывались в одну и ту же позицию
        # а генерировались заново. Будет выглядеть динамичнее.
        self.is_attack_mode = False
        self.is_guardian_active = False
        self.packets = []
        for device in self.devices:
            device.heal()
        self.server = Server()
        self.guardian.reset()
        self.stats = {'passed': 0, 'dropped': 0}
        self.attack_button.text = "НАЧАТЬ АТАКУ"
        self.guardian_button.text = "АКТИВИРОВАТЬ СТРАЖА"

    def run(self):
        # Вечный двигатель симуляции
        while self.running_flag:
            self.clock.tick(fps)
            self.handle_events()
            self.update()
            self.draw()
        pygame.quit()

if __name__ == '__main__':
    sim = Simulation()
    sim.run()
