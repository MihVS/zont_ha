from homeassistant.const import (
    UnitOfTemperature, UnitOfElectricPotential, PERCENTAGE, UnitOfPressure,
    SIGNAL_STRENGTH_DECIBELS_MILLIWATT, UnitOfVolumeFlowRate, UnitOfSpeed,
    UnitOfVolume, UnitOfFrequency, UnitOfPower, UnitOfApparentPower,
    UnitOfReactivePower, UnitOfEnergy, UnitOfRatio
)

DOMAIN = 'zont_ha'
MANUFACTURER = 'MicroLine'
ENTRIES = 'entries'
CURRENT_ENTITY_IDS = 'current_entity_ids'

ZONT_API_URLS = [
    'https://my.zont.online/',
    'https://lk.zont-online.ru/',
    'https://zont-online.com/',
]

ZONT_API_URL_ROOT = 'api/'
ZONT_API_URL = ZONT_API_URL_ROOT + 'widget/v3/'

URL_GET_DEVICES_OLD = ZONT_API_URL_ROOT + 'devices'
URL_SEND_COMMAND_ZONT_OLD = ZONT_API_URL_ROOT + 'send_z3k_command'

URL_GET_DEVICES = ZONT_API_URL + 'devices'
URL_SET_GUARD = ZONT_API_URL + 'set_guard'
URL_ACTIVATE_HEATING_MODE = ZONT_API_URL + 'activate_heating_mode'

URL_TOKEN = ZONT_API_URL + 'authtokens'

UNIT_BY_TYPE = {
    'temperature': UnitOfTemperature.CELSIUS,
    'humidity': PERCENTAGE,
    'voltage': UnitOfElectricPotential.VOLT,
    'modulation': PERCENTAGE,
    'pressure': UnitOfPressure.BAR,
    'leakage': UnitOfElectricPotential.VOLT,
    'motion': UnitOfElectricPotential.VOLT,
    'smoke': UnitOfElectricPotential.VOLT,
    'opening': UnitOfElectricPotential.VOLT,
    'room_thermostat': UnitOfElectricPotential.VOLT,
    'power_source': UnitOfEnergy.KILO_WATT_HOUR,
    'discrete': UnitOfElectricPotential.VOLT,
    'signal_strength': SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
    'battery': PERCENTAGE,
    'signal_level': PERCENTAGE
}

VALID_UNITS = {
    'л/мин': UnitOfVolumeFlowRate.LITERS_PER_MINUTE,
    'л': UnitOfVolume.LITERS,
    'м³/ч': UnitOfVolumeFlowRate.CUBIC_METERS_PER_HOUR,
    'txt': None,
    'дБм': SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
    'бар': UnitOfPressure.BAR,
    '°': UnitOfTemperature.CELSIUS,
    '%': PERCENTAGE,
    'В': UnitOfElectricPotential.VOLT,
    'км/ч': UnitOfSpeed.KILOMETERS_PER_HOUR,
    'Гц': UnitOfFrequency.HERTZ,
    'Вт': UnitOfPower.WATT,
    'ВА': UnitOfApparentPower.VOLT_AMPERE,
    'ВАР': UnitOfReactivePower.VOLT_AMPERE_REACTIVE,
    'кВт•ч': UnitOfEnergy.KILO_WATT_HOUR,
    'ppm': UnitOfRatio.PARTS_PER_MILLION,
    'battery': PERCENTAGE
}

ZONT_SENSOR_TYPE = {
    'dhw_speed': 'volume_flow_rate',
    'tap': None,
    'sim_paid_until': 'date',
    'connection': None,
    'signal_level': None,
}

SENSOR_TYPE_ICON = {
    'boiler_failure_text': 'mdi:wrench-outline',
    'dhw_speed': 'mdi:waves-arrow-right',
    'modulation': 'mdi:fire',
    'signal_strength': 'mdi:wifi-arrow-up-down',
    'pump': 'mdi:pump',
    'tap': 'mdi:valve',
    'sim_paid_until': 'mdi:sim',
    'connection': 'mdi:access-point-network',
    'signal_level': 'mdi:signal',
}

VALID_TYPE_SENSOR = {
    'pressure': 'бар',
    'temperature': '°',
    'speed': 'км/ч',
    'volume': 'л',
    'volume_flow_rate': ('л/ч', 'м³/ч'),
    'frequency': ('Гц', 'об/мин'),
    'power': ('Вт', 'ВА'),
    'reactive_power': 'ВАР',
    'volatile_organic_compounds_parts': 'ppm',
    'energy': 'кВт•ч'
}

# Названия каналов связи прибора для сенсора "Канал связи".
CONNECTION_CHANNELS = {
    'wifi': 'Wi-Fi',
    'gsm': 'GSM',
    'ethernet': 'Ethernet',
}

BINARY_SENSOR_TYPES = (
    'leakage', 'smoke', 'opening', 'motion', 'discrete', 'boiler_failure',
    'room_thermostat', 'pump',
)

# Флаги адаптера цифровой шины, для которых создаются бинарные сенсоры.
ADAPTER_FLAGS = {
    'f': 'Ошибка',
    'ch': 'Отопление',
    'dhw': 'ГВС',
    'fl': 'Горелка',
}

MIN_TEMP_AIR = 5
MAX_TEMP_AIR = 35
MIN_TEMP_GVS = 25
MAX_TEMP_GVS = 75
MIN_TEMP_FLOOR = 15
MAX_TEMP_FLOOR = 45
MIN_TEMP_HEATING = 5
MAX_TEMP_HEATING = 80
MATCHES_GVS = ('гвс', 'горяч', 'вода', 'бкн', 'гидро', 'подача',)
MATCHES_FLOOR = ('пол', 'тёплый',)
MATCHES_HEATING = ('теплонос',)

BUTTON_ZONT = 'button'
SWITCH_ZONT = 'toggle_button'

PLATFORMS = [
    'sensor',
    'binary_sensor',
    'switch',
    'button',
    'climate',
    'alarm_control_panel',
    'device_tracker'
]

COUNTER_REPEAT = 18
COUNTER_CONNECT = 10
TIME_OUT_UPDATE_DATA = 10
TIME_OUT_REPEAT = 10
TIME_OUT_REQUEST = 2
TIME_UPDATE = 60

ID_MODELS_THERMOSTAT_ZONT = ('T100', 'T102')
PLUS = '+'
PRO = 'pro'

STATES_CAR = {
    'engine_on': 'Двигатель заведён',
    'engine_block': 'Состояние блокировки двигателя',
    'siren': 'Состояние сирены',
    'door_front_left': 'Передняя левая дверь открыта',
    'door_front_right': 'Передняя правая дверь открыта',
    'door_rear_left': 'Задняя левая дверь открыта',
    'door_rear_right': 'Задняя правая дверь открыта',
    'trunk': 'Багажник открыт',
    'hood': 'Капот открыт'
}

NO_ERROR = 'Ошибок нет'

HEATING_MODES = {
    'комфорт': 'mdi:emoticon-happy-outline',
    'эко': 'mdi:leaf-circle-outline',
    'лето': 'mdi:weather-sunny',
    'расписание': 'mdi:clock-outline',
    'выкл': 'mdi:power',
    'тишина': 'mdi:sleep',
    'дома': 'mdi:home-outline',
    'не дома': 'mdi:home-off-outline',
    'гвс': 'mdi:water-boiler',
}

PERCENT_BATTERY = {
    3.0: 95,
    2.9: 80,
    2.8: 65,
    2.7: 50,
    2.6: 35,
    2.5: 20,
    2.4: 10,
    2.3: 5
}
