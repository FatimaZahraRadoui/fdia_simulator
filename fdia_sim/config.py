"""Configuration of the simulated irrigation system (all values are editable)."""
from dataclasses import dataclass

DT_MIN = 10                 # sampling period in minutes
SPD = 24 * 60 // DT_MIN     # steps per day (= 144)


@dataclass
class EnvConfig:
    """Parameters of the soil, the sensors and the irrigation controller."""
    days: int = 20
    n_sensors: int = 3
    theta0: float = 30.0
    wilting: float = 15.0
    saturation: float = 40.0
    et_peak: float = 0.085
    et_night_frac: float = 0.08
    weather_sd: float = 0.25
    rain_prob_per_day: float = 0.08
    rain_total: tuple = (3.0, 8.0)
    rain_steps: int = 6
    irr_rate: float = 0.55
    theta_low: float = 22.0
    theta_high: float = 30.0
    irr_max_steps: int = 24
    flow_l_per_min: float = 12.0
    sensor_noise: float = 0.25
    sensor_offset_sd: float = 0.5
    quant: float = 0.05
    fault_rate_per_day: float = 0.3
    stress_below: float = 18.0
    waste_above: float = 36.0

    @property
    def steps(self) -> int:
        """Total number of 10-minute steps of one simulated stream."""
        return self.days * SPD
