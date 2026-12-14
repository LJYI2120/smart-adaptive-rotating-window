#include "bme280_monitor.h"

#include <Wire.h>

namespace {

constexpr uint8_t kRegisterChipId = 0xD0u;
constexpr uint8_t kRegisterCalibration = 0x88u;
constexpr uint8_t kRegisterHumidityCalibration = 0xE1u;
constexpr uint8_t kRegisterHumidityControl = 0xF2u;
constexpr uint8_t kRegisterMeasureControl = 0xF4u;
constexpr uint8_t kRegisterData = 0xF7u;
constexpr uint8_t kBme280ChipId = 0x60u;

uint16_t u16Little(const uint8_t *data) {
  return static_cast<uint16_t>(
      static_cast<uint16_t>(data[0]) |
      (static_cast<uint16_t>(data[1]) << 8u));
}

int16_t s16Little(const uint8_t *data) {
  return static_cast<int16_t>(u16Little(data));
}

}  // namespace

bool Bme280Monitor::read_register(uint8_t address,
                                  uint8_t reg,
                                  uint8_t *data,
                                  size_t length) {
  Wire.beginTransmission(address);
  Wire.write(reg);
  if (Wire.endTransmission(false) != 0u) {
    return false;
  }
  if (static_cast<size_t>(
          Wire.requestFrom(address, static_cast<uint8_t>(length))) != length) {
    return false;
  }
  for (size_t index = 0u; index < length; ++index) {
    if (Wire.available() <= 0) {
      return false;
    }
    data[index] = static_cast<uint8_t>(Wire.read());
  }
  return true;
}

bool Bme280Monitor::write_register(uint8_t address,
                                   uint8_t reg,
                                   uint8_t value) {
  Wire.beginTransmission(address);
  Wire.write(reg);
  Wire.write(value);
  return Wire.endTransmission() == 0u;
}

bool Bme280Monitor::initialize(uint8_t address) {
  uint8_t chip_id = 0u;
  if (!read_register(address, kRegisterChipId, &chip_id, 1u) ||
      chip_id != kBme280ChipId) {
    return false;
  }

  uint8_t calibration[26] = {};
  uint8_t humidity_calibration[7] = {};
  if (!read_register(
          address, kRegisterCalibration, calibration, sizeof(calibration)) ||
      !read_register(address,
                     kRegisterHumidityCalibration,
                     humidity_calibration,
                     sizeof(humidity_calibration))) {
    return false;
  }

  dig_t1_ = u16Little(&calibration[0]);
  dig_t2_ = s16Little(&calibration[2]);
  dig_t3_ = s16Little(&calibration[4]);
  dig_p1_ = u16Little(&calibration[6]);
  dig_p2_ = s16Little(&calibration[8]);
  dig_p3_ = s16Little(&calibration[10]);
  dig_p4_ = s16Little(&calibration[12]);
  dig_p5_ = s16Little(&calibration[14]);
  dig_p6_ = s16Little(&calibration[16]);
  dig_p7_ = s16Little(&calibration[18]);
  dig_p8_ = s16Little(&calibration[20]);
  dig_p9_ = s16Little(&calibration[22]);
  dig_h1_ = calibration[25];
  dig_h2_ = s16Little(&humidity_calibration[0]);
  dig_h3_ = humidity_calibration[2];
  dig_h4_ = static_cast<int16_t>(
      (static_cast<int16_t>(humidity_calibration[3]) << 4u) |
      (humidity_calibration[4] & 0x0Fu));
  dig_h5_ = static_cast<int16_t>(
      (static_cast<int16_t>(humidity_calibration[5]) << 4u) |
      (humidity_calibration[4] >> 4u));
  dig_h6_ = static_cast<int8_t>(humidity_calibration[6]);

  address_ = address;
  return write_register(address_, kRegisterHumidityControl, 0x01u) &&
         write_register(address_, kRegisterMeasureControl, 0x27u);
}

bool Bme280Monitor::begin() {
  available_ = initialize(0x76u) || initialize(0x77u);
  return available_;
}

bool Bme280Monitor::read(float &temperature_c,
                         float &humidity_percent,
                         float &pressure_hpa) {
  if (!available_) {
    return false;
  }
  uint8_t data[8] = {};
  if (!read_register(address_, kRegisterData, data, sizeof(data))) {
    available_ = false;
    return false;
  }
  const uint32_t adc_pressure =
      (static_cast<uint32_t>(data[0]) << 12u) |
      (static_cast<uint32_t>(data[1]) << 4u) |
      (static_cast<uint32_t>(data[2]) >> 4u);
  const uint32_t adc_temperature =
      (static_cast<uint32_t>(data[3]) << 12u) |
      (static_cast<uint32_t>(data[4]) << 4u) |
      (static_cast<uint32_t>(data[5]) >> 4u);
  const uint32_t adc_humidity =
      (static_cast<uint32_t>(data[6]) << 8u) |
      static_cast<uint32_t>(data[7]);
  return compensate(
      adc_temperature,
      adc_pressure,
      adc_humidity,
      temperature_c,
      humidity_percent,
      pressure_hpa);
}

bool Bme280Monitor::compensate(uint32_t adc_temperature,
                               uint32_t adc_pressure,
                               uint32_t adc_humidity,
                               float &temperature_c,
                               float &humidity_percent,
                               float &pressure_hpa) {
  int32_t var1 = 0;
  int32_t var2 = 0;
  const int32_t adc_t = static_cast<int32_t>(adc_temperature);
  var1 = static_cast<int32_t>(
      (adc_t / 8 - static_cast<int32_t>(dig_t1_) * 2) * dig_t2_);
  var1 /= 2048;
  var2 = adc_t / 16 - static_cast<int32_t>(dig_t1_);
  var2 = (var2 * var2) / 4096 * dig_t3_ / 16384;
  t_fine_ = var1 + var2;
  const int32_t temperature_hundredths =
      (t_fine_ * 5 + 128) / 256;

  int64_t pressure_var1 = static_cast<int64_t>(t_fine_) - 128000;
  int64_t pressure_var2 =
      pressure_var1 * pressure_var1 * dig_p6_;
  pressure_var2 += pressure_var1 * dig_p5_ * 131072;
  pressure_var2 += static_cast<int64_t>(dig_p4_) * 34359738368;
  pressure_var1 =
      pressure_var1 * pressure_var1 * dig_p3_ / 256 +
      pressure_var1 * dig_p2_ * 4096;
  const int64_t pressure_constant = 140737488355328;
  pressure_var1 =
      (pressure_constant + pressure_var1) * dig_p1_ / 8589934592;
  int64_t pressure = 0;
  if (pressure_var1 != 0) {
    pressure = 1048576 - static_cast<int64_t>(adc_pressure);
    pressure =
        ((pressure * 2147483648) - pressure_var2) * 3125 / pressure_var1;
    pressure_var1 =
        static_cast<int64_t>(dig_p9_) * (pressure / 8192) *
        (pressure / 8192) / 33554432;
    pressure_var2 =
        static_cast<int64_t>(dig_p8_) * pressure / 524288;
    pressure = (pressure + pressure_var1 + pressure_var2) / 256 +
               static_cast<int64_t>(dig_p7_) * 16;
    pressure /= 256;
  }

  int64_t humidity_var1 = static_cast<int64_t>(t_fine_) - 76800;
  int64_t humidity_var2 = static_cast<int64_t>(adc_humidity) * 16384;
  int64_t humidity_var3 = static_cast<int64_t>(dig_h4_) * 1048576;
  int64_t humidity_var4 = static_cast<int64_t>(dig_h5_) * humidity_var1;
  int64_t humidity_var5 =
      ((humidity_var2 - humidity_var3 - humidity_var4) + 16384) / 32768;
  humidity_var2 = humidity_var1 * dig_h6_ / 1024;
  humidity_var3 = humidity_var1 * dig_h3_ / 2048;
  humidity_var4 =
      (humidity_var2 * (humidity_var3 + 32768)) / 1024 + 2097152;
  humidity_var2 = (humidity_var4 * dig_h2_ + 8192) / 16384;
  humidity_var3 = humidity_var5 * humidity_var2;
  humidity_var4 =
      ((humidity_var3 / 32768) * (humidity_var3 / 32768)) / 128;
  humidity_var5 =
      humidity_var3 - humidity_var4 * dig_h1_ / 16;
  humidity_var5 = humidity_var5 < 0 ? 0 : humidity_var5;
  humidity_var5 = humidity_var5 > 419430400 ? 419430400 : humidity_var5;
  const uint32_t humidity = static_cast<uint32_t>(humidity_var5 / 4096);

  temperature_c = static_cast<float>(temperature_hundredths) / 100.0f;
  pressure_hpa = static_cast<float>(pressure) / 100.0f;
  humidity_percent = static_cast<float>(humidity) / 1024.0f;
  return true;
}
