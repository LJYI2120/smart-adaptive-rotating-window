#ifndef SMART_WINDOW_BME280_MONITOR_H
#define SMART_WINDOW_BME280_MONITOR_H

#include <Arduino.h>

class Bme280Monitor {
 public:
  bool begin();
  bool read(float &temperature_c, float &humidity_percent,
            float &pressure_hpa);

 private:
  bool read_register(uint8_t address, uint8_t reg, uint8_t *data,
                     size_t length);
  bool write_register(uint8_t address, uint8_t reg, uint8_t value);
  bool initialize(uint8_t address);
  bool compensate(uint32_t adc_temperature, uint32_t adc_pressure,
                  uint32_t adc_humidity, float &temperature_c,
                  float &humidity_percent, float &pressure_hpa);

  uint8_t address_ = 0u;
  bool available_ = false;
  uint16_t dig_t1_ = 0u;
  int16_t dig_t2_ = 0;
  int16_t dig_t3_ = 0;
  uint16_t dig_p1_ = 0u;
  int16_t dig_p2_ = 0;
  int16_t dig_p3_ = 0;
  int16_t dig_p4_ = 0;
  int16_t dig_p5_ = 0;
  int16_t dig_p6_ = 0;
  int16_t dig_p7_ = 0;
  int16_t dig_p8_ = 0;
  int16_t dig_p9_ = 0;
  uint8_t dig_h1_ = 0u;
  int16_t dig_h2_ = 0;
  uint8_t dig_h3_ = 0u;
  int16_t dig_h4_ = 0;
  int16_t dig_h5_ = 0;
  int8_t dig_h6_ = 0;
  int32_t t_fine_ = 0;
};

#endif
