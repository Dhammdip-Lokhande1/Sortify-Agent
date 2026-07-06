# Utility for calculating CO2 equivalents (CO2e) based on activity usage
FACTOR_GRID_ELECTRICITY = 0.385  # kg CO2e per kWh
FACTOR_NATURAL_GAS = 0.185  # kg CO2e per kWh

def calculate_footprint(electricity_kwh, gas_kwh):
    electricity_footprint = electricity_kwh * FACTOR_GRID_ELECTRICITY
    gas_footprint = gas_kwh * FACTOR_NATURAL_GAS
    return electricity_footprint + gas_footprint