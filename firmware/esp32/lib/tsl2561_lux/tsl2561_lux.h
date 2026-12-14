#ifndef SMART_WINDOW_TSL2561_LUX_H
#define SMART_WINDOW_TSL2561_LUX_H

#include <cstdint>

namespace smart_window {

// Integer implementation of the TSL2561 T/FN/CL package piecewise lux
// equation. The result is an estimated illuminance, not solar irradiance.

enum class Tsl2561Integration : std::uint8_t {
  k13Ms = 0u,
  k101Ms = 1u,
  k402Ms = 2u,
};

enum class Tsl2561Gain : std::uint8_t {
  k1x = 0u,
  k16x = 1u,
};

constexpr std::uint32_t kTsl2561SaturatedLux = 65536u;

inline std::uint32_t tsl2561ChannelScale(Tsl2561Integration integration,
                                         Tsl2561Gain gain) {
  std::uint64_t scale = 0u;
  switch (integration) {
    case Tsl2561Integration::k13Ms:
      scale = 0x7517u;
      break;
    case Tsl2561Integration::k101Ms:
      scale = 0x0FE7u;
      break;
    case Tsl2561Integration::k402Ms:
      scale = 1u << 10u;
      break;
  }
  if (gain == Tsl2561Gain::k1x) {
    scale <<= 4u;
  }
  return static_cast<std::uint32_t>(scale);
}

inline std::uint16_t tsl2561ClipThreshold(Tsl2561Integration integration) {
  switch (integration) {
    case Tsl2561Integration::k13Ms:
      return 4900u;
    case Tsl2561Integration::k101Ms:
      return 37000u;
    case Tsl2561Integration::k402Ms:
      return 65000u;
  }
  return 0u;
}

inline std::uint32_t estimateTsl2561Lux(std::uint16_t broadband,
                                        std::uint16_t infrared,
                                        Tsl2561Integration integration,
                                        Tsl2561Gain gain) {
  const std::uint16_t clip_threshold =
      tsl2561ClipThreshold(integration);
  if ((broadband > clip_threshold) || (infrared > clip_threshold)) {
    return kTsl2561SaturatedLux;
  }

  const std::uint32_t scale = tsl2561ChannelScale(integration, gain);
  const std::uint64_t channel0 =
      (static_cast<std::uint64_t>(broadband) * scale) >> 10u;
  const std::uint64_t channel1 =
      (static_cast<std::uint64_t>(infrared) * scale) >> 10u;
  const std::uint64_t ratio1 =
      (channel0 == 0u) ? 0u : ((channel1 << 10u) / channel0);
  const std::uint64_t ratio = (ratio1 + 1u) >> 1u;

  std::uint32_t broadband_coefficient = 0u;
  std::uint32_t infrared_coefficient = 0u;
  if (ratio <= 0x0040u) {
    broadband_coefficient = 0x01F2u;
    infrared_coefficient = 0x01BEu;
  } else if (ratio <= 0x0080u) {
    broadband_coefficient = 0x0214u;
    infrared_coefficient = 0x02D1u;
  } else if (ratio <= 0x00C0u) {
    broadband_coefficient = 0x023Fu;
    infrared_coefficient = 0x037Bu;
  } else if (ratio <= 0x0100u) {
    broadband_coefficient = 0x0270u;
    infrared_coefficient = 0x03FEu;
  } else if (ratio <= 0x0138u) {
    broadband_coefficient = 0x016Fu;
    infrared_coefficient = 0x01FCu;
  } else if (ratio <= 0x019Au) {
    broadband_coefficient = 0x00D2u;
    infrared_coefficient = 0x00FBu;
  } else if (ratio <= 0x029Au) {
    broadband_coefficient = 0x0018u;
    infrared_coefficient = 0x0012u;
  }

  const std::uint64_t broadband_term = channel0 * broadband_coefficient;
  const std::uint64_t infrared_term = channel1 * infrared_coefficient;
  if (broadband_term <= infrared_term) {
    return 0u;
  }
  const std::uint64_t rounded =
      broadband_term - infrared_term + (1u << 13u);
  return static_cast<std::uint32_t>(rounded >> 14u);
}

}  // namespace smart_window

#endif
