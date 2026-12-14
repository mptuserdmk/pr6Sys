#include <Servo.h>

const uint8_t SERVO_PIN = 9;
const uint32_t BAUD_RATE = 9600UL;

Servo servoMotor;
int currentAngle = 90;
String inputBuffer = "";

bool isDigitsOnly(const String& str) {
  if (str.length() == 0) {
    return false;
  }
  for (unsigned int i = 0; i < str.length(); ++i) {
    if (!isDigit(str[i])) {
      return false;
    }
  }
  return true;
}

void processCommand(String cmd) {
  cmd.trim();
  if (cmd.length() == 0) {
    return;
  }

  if (cmd == "PING") {
    Serial.println(F("PONG"));
    return;
  }

  if (!isDigitsOnly(cmd)) {
    Serial.print(F("ERR: Некорректная команда: "));
    Serial.println(cmd);
    return;
  }

  int targetAngle = cmd.toInt();
  if (targetAngle < 0 || targetAngle > 180) {
    Serial.print(F("ERR: Угол вне диапазона (0-180): "));
    Serial.println(targetAngle);
    return;
  }

  currentAngle = targetAngle;
  servoMotor.write(currentAngle);

  Serial.print(F("OK: Угол установлен на "));
  Serial.print(currentAngle);
  Serial.println(F("°"));
}

void setup() {
  Serial.begin(BAUD_RATE);
  servoMotor.attach(SERVO_PIN);
  servoMotor.write(currentAngle);
  inputBuffer.reserve(32);

  Serial.print(F("READY: Сервопривод готов (пин 9, угол "));
  Serial.print(currentAngle);
  Serial.println(F("°)"));
}

void loop() {
  while (Serial.available() > 0) {
    char incoming = (char)Serial.read();
    if (incoming == '\n' || incoming == '\r') {
      if (inputBuffer.length() > 0) {
        processCommand(inputBuffer);
        inputBuffer = "";
      }
    } else if (inputBuffer.length() < 30) {
      inputBuffer += incoming;
    }
  }
}
