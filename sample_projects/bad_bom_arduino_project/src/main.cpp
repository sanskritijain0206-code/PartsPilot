#include <Arduino.h>
#include <Servo.h>

// Motor driver PWM output (L298N ENA)
#define MOTOR_PWM_PIN 5
#define SERVO_PIN 6

Servo steering;

void setup() {
    pinMode(MOTOR_PWM_PIN, OUTPUT);
    steering.attach(SERVO_PIN);
    Serial.begin(9600);
    Serial.println("Robot Controller Initialized");
}

void loop() {
    analogWrite(MOTOR_PWM_PIN, 128);
    steering.write(90);
    delay(1000);
}
