# Практическая работа №6: Графическое приложение на Python для управления сервоприводом Arduino

Аппаратно-программная система управления углом поворота сервопривода SG90 (0°–180°) на Arduino Uno из графического приложения на Python по последовательному порту (UART, 9600 бод).

## Стек технологий
- Python 3 (`tkinter`, `ttk`, `pyserial`, `threading`, `queue`)
- C / C++ (Arduino Wiring, `<Servo.h>`)
- Arduino Uno (ATmega328P) + сервопривод SG90 (пин `D9`)
- Интерактивная схема: [Cirkit Designer](https://app.cirkitdesigner.com/project/1013e496-63a6-47f6-ada2-6b0209f6f474)

## Установка и запуск
```bash
pip install -r requirements.txt
```
1. Загрузите `sketch.ino` на плату Arduino Uno (сигнальный провод сервопривода подключён к пину `D9`, питание к `5V`, земля к `GND`).
2. Запустите графическое приложение:
```bash
python servo_control.py
```
3. Выберите COM-порт Arduino и нажмите **«Подключить»**.
