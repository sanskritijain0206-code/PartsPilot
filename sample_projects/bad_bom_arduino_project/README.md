# Weather Rover

A two-wheel rover that drives around and logs barometric pressure.

## Features

- Reads barometric pressure from the BMP280 sensor every second
- Drives both wheels through the L298N motor driver with PWM speed control

## Hardware

See `BOM.csv`. The motor driver's ENA (PWM) input is connected to pin 9.

## Build

```bash
pio run
```
