import json
import logging
from collections import namedtuple
from http import HTTPStatus

from aiohttp import ClientResponse

from homeassistant.components.alarm_control_panel.const import (
    AlarmControlPanelState
)
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from .enums import GuardState
from .enums import TypeOfSensor, StateOfSensor, TypeOfCircuit
from .exceptions import InvalidAuthZont, StateGuardError
from .models_zont_v1 import AccountZontOld, DeviceZontOld
from .models_zont_v3 import (
    AccountZont, ErrorZont, SensorZONT, DeviceZONT, CircuitZONT,
    HeatingModeZONT, GuardZoneZONT, StatusZONT,
    ToggleButtonsZONT, ButtonZONT
)
from .utils import check_send_command, get_tap_state
from .zont_request import ZontRequestManager
from ..const import (
    URL_GET_DEVICES, URL_SEND_COMMAND_ZONT_OLD,
    MIN_TEMP_AIR, MAX_TEMP_AIR, MIN_TEMP_GVS, MAX_TEMP_GVS, MIN_TEMP_FLOOR,
    MAX_TEMP_FLOOR, MATCHES_GVS, MATCHES_FLOOR,
    BINARY_SENSOR_TYPES, URL_GET_DEVICES_OLD, NO_ERROR, ADAPTER_FLAGS,
    ZONT_API_URL, MATCHES_HEATING, MIN_TEMP_HEATING, MAX_TEMP_HEATING,
    CONNECTION_CHANNELS,
)

_LOGGER = logging.getLogger(__name__)

StateZont = namedtuple('StateZont', [
    'unknown', 'disabled', 'enabled', 'disabling', 'enabling'
])

TypeBinarySensorZont = namedtuple('TypeBinarySensorZont', [
    'leakage', 'smoke', 'opening', 'motion', 'discrete', 'boiler_failure',
    'room_thermostat', 'pump'
])

type_binary_sensor = TypeBinarySensorZont(*BINARY_SENSOR_TYPES)

AUTH_ERROR_STATUSES = (HTTPStatus.UNAUTHORIZED, HTTPStatus.FORBIDDEN)


def raise_for_auth_error(status_code: int, text: str) -> None:
    """Токен отозван или неверен — повторы тут не помогут."""
    if status_code in AUTH_ERROR_STATUSES:
        raise InvalidAuthZont(f'API ZONT отклонил токен: {status_code} {text}')


class Zont:
    """Класс контроллера zont"""

    def __init__(self,
                 hass: HomeAssistant,
                 mail: str,
                 token: str,
                 selected_devices: list[str] | None = None):
        self.data: AccountZont | None = None
        self.data_old: AccountZontOld = AccountZontOld()
        self.error: ErrorZont | None = None
        self.headers = {
            'X-ZONT-Token': token,
            'X-ZONT-Client': mail,
            'Content-Type': 'application/json'
        }
        self.selected_devices = list(selected_devices or [])
        self.mail = mail
        self.session = async_get_clientsession(hass)
        self.manager = ZontRequestManager(self.session)
        _LOGGER.debug(f'Создан объект Zont')

    async def init_old_data(self):
        """Инициализирует данные из API V1"""
        response = await self.manager.request(
            method='POST',
            path=URL_GET_DEVICES_OLD,
            idempotent=True,
            headers=self.headers
        )
        text = await response.text()
        status_code = response.status
        raise_for_auth_error(status_code, text)
        if status_code != HTTPStatus.OK:
            _LOGGER.error(f'Не удалось получить данные из API V1. '
                          f'Status code: {status_code}. Text: {text}')
            return
        self.data_old = AccountZontOld.model_validate_json(text)
        _LOGGER.debug(f'For {self.mail} initialized old_data from API V1.')

    async def get_update(self):
        """Получаем обновление данных Zont"""
        response = await self.manager.request(
            method='GET',
            path=URL_GET_DEVICES,
            headers=self.headers
        )
        text = await response.text()
        status_code = response.status
        raise_for_auth_error(status_code, text)
        if status_code != HTTPStatus.OK:
            self.error = ErrorZont.model_validate_json(text)
            _LOGGER.error(self.error.error_ui)
            return

        data_json = json.loads(text)
        devices = data_json.get('devices')
        if not self.selected_devices:
            for device in devices:
                self.selected_devices.append(str(device.get('id')))
        actual_devices = list(filter(self._is_selected, devices))
        data_json.update({'devices': actual_devices})
        self.data = AccountZont.model_validate(data_json)
        self._create_sensors()
        _LOGGER.debug(f'Данные аккаунта {self.mail} обновлены. API V3')
        return status_code

    def _is_selected(self, device: dict) -> bool:
        return str(device.get('id')) in self.selected_devices

    def _create_sensors(self):
        """Создает дополнительные сенсоры"""
        for device in self.data.devices:
            self._create_radio_sensors(device)
            self._create_sensors_of_boiler(device)
            self._create_actuator_sensors(device)
            self._create_adapter_sensors(device)
            self._create_sim_sensor(device)
            self._create_connection_sensors(device)

    @staticmethod
    def _create_radio_sensors(device: DeviceZONT):
        """
        Создает дополнительные сенсоры
        уровня батареи и связи для радио датчиков
        """
        for i in range(len(device.sensors)):
            sensor = device.sensors[i]
            if sensor.battery:
                device.sensors.append(SensorZONT(
                    id=f'{sensor.id}_rssi',
                    name=f'{sensor.name}_rssi',
                    type=TypeOfSensor.SIGNAL_STRENGTH,
                    status=StateOfSensor.OK,
                    value=sensor.rssi,
                    unit='дБм'
                ))
                device.sensors.append(SensorZONT(
                    id=f'{sensor.id}_battery',
                    name=f'{sensor.name}_battery',
                    type=TypeOfSensor.BATTERY,
                    status=StateOfSensor.OK,
                    value=sensor.battery,
                    unit='%'
                ))

    @staticmethod
    def _create_boiler_error_sensor(boiler: CircuitZONT, device: DeviceZONT):
        """Создает сенсор ошибок котла."""
        text = NO_ERROR
        if boiler.error is not None:
            text = f'{boiler.error.oem} | {boiler.error.text}'
        device.sensors.append(SensorZONT(
            id=f'{boiler.id}_boiler_error',
            name=f'{boiler.name}_ошибка',
            type=TypeOfSensor.BOILER_FAILURE_TEXT,
            status=StateOfSensor.OK,
            value=text,
            unit='txt'
        ))

    @staticmethod
    def _create_boiler_active_sensor(boiler: CircuitZONT, device: DeviceZONT):
        """Создает сенсор работы котла."""
        device.sensors.append(SensorZONT(
            id=f'{boiler.id}_boiler',
            name=f'{boiler.name}_состояние',
            type=TypeOfSensor.ROOM_THERMOSTAT,
            status=StateOfSensor.OK,
            triggered=boiler.active,
        ))

    @staticmethod
    def _create_boiler_target_temp_sensor(boiler: CircuitZONT,
                                           device: DeviceZONT):
        """
        Создает сенсор, отражающий целевую
        или рассчитанную температуру для контура котла.
        """
        device.sensors.append(SensorZONT(
            id=f'{boiler.id}_boiler_target_temp',
            name=f'{boiler.name}_целевая_температура',
            type=TypeOfSensor.TEMPERATURE,
            status=StateOfSensor.OK,
            value=boiler.target_temp,
            unit='ºC'
        ))

    @staticmethod
    def _create_boiler_actual_temp_sensor(boiler: CircuitZONT,
                                           device: DeviceZONT):
        """
        Создает сенсор, отражающий актуальную температуру для контура котла.
        """
        device.sensors.append(SensorZONT(
            id=f'{boiler.id}_boiler_actual_temp',
            name=f'{boiler.name}_актуальная_температура',
            type=TypeOfSensor.TEMPERATURE,
            status=StateOfSensor.OK,
            value=boiler.actual_temp,
            unit='ºC'
        ))

    def _create_sensors_of_boiler(self, device: DeviceZONT):
        """Создаёт дополнительные сенсоры котла"""
        for circuit in device.circuits:
            if circuit.type == TypeOfCircuit.BOILER:
                self._create_boiler_error_sensor(circuit, device)
                self._create_boiler_active_sensor(circuit, device)
                self._create_boiler_target_temp_sensor(circuit, device)
                self._create_boiler_actual_temp_sensor(circuit, device)

    @staticmethod
    def _create_actuator_sensors(device: DeviceZONT):
        """
        Создаёт сенсоры насосов, реле и смесителей.
        Управлять ими через API v3 нельзя, поэтому только состояние.
        """
        if device.actuators is None:
            return
        for pump in device.actuators.pumps:
            device.sensors.append(SensorZONT(
                id=f'{pump.id}_pump',
                name=pump.name,
                type=TypeOfSensor.PUMP,
                status=StateOfSensor.OK,
                triggered=None if pump.unknown else pump.on,
                attributes={
                    'summer_mode': pump.summer_mode,
                    'testing': pump.testing,
                },
            ))
        for relay in device.actuators.relays:
            device.sensors.append(SensorZONT(
                id=f'{relay.id}_relay',
                name=relay.name,
                type=TypeOfSensor.DISCRETE,
                status=StateOfSensor.OK,
                triggered=None if relay.unknown else relay.on,
                attributes={
                    'failed': relay.failed,
                    'testing': relay.testing,
                },
            ))
        for tap in device.actuators.taps:
            device.sensors.append(SensorZONT(
                id=f'{tap.id}_tap',
                name=tap.name,
                type=TypeOfSensor.TAP,
                status=StateOfSensor.OK,
                value=None if tap.unknown else get_tap_state(tap),
                unit='txt',
                attributes={'testing': tap.testing},
            ))

    @staticmethod
    def _create_adapter_sensors(device: DeviceZONT):
        """
        Создаёт для каждого адаптера цифровой шины бинарные сенсоры
        флагов: авария, отопление, ГВС, горелка. Числовые значения АЦШ
        ZONT и так отдаёт в датчиках.
        """
        if device.actuators is None:
            return
        for adapter in device.actuators.adapters:
            # Без связи с АЦШ или котлом флаги в status старые.
            no_data = adapter.unknown or adapter.no_connection
            values = {
                flag.get('flag'): flag.get('value')
                for flag in adapter.status or []
            }
            for code, name in ADAPTER_FLAGS.items():
                # Пока горелка не горит, адаптер не присылает флаги:
                # нет булева значения - флаг выключен.
                value = values.get(code) is True
                device.sensors.append(SensorZONT(
                    id=f'{adapter.id}_{code}',
                    name=f'{adapter.name} {name}',
                    type=(TypeOfSensor.BOILER_FAILURE if code == 'f'
                          else TypeOfSensor.ROOM_THERMOSTAT),
                    status=StateOfSensor.OK,
                    triggered=None if no_data else value,
                ))

    @staticmethod
    def _create_sim_sensor(device: DeviceZONT):
        """Создаёт сенсор даты, до которой оплачена сим-карта."""
        if device.sim_info is None or not device.sim_info.sim_paid_until:
            return
        device.sensors.append(SensorZONT(
            id='sim_paid_until',
            name='SIM оплачена до',
            type=TypeOfSensor.SIM_PAID_UNTIL,
            status=StateOfSensor.OK,
            value=device.sim_info.sim_paid_until,
        ))

    @staticmethod
    def _create_connection_sensors(device: DeviceZONT):
        """Создаёт сенсоры канала связи и уровня сигнала Wi-Fi и GSM."""
        connection = device.connection
        if connection is None:
            return
        if connection.conn_state is not None:
            channel = connection.conn_state.connection_channel
            device.sensors.append(SensorZONT(
                id='connection_channel',
                name='Канал связи',
                type=TypeOfSensor.CONNECTION,
                status=StateOfSensor.OK,
                # Незнакомый канал показываем как пришёл из API.
                value=CONNECTION_CHANNELS.get(channel, channel),
                unit='txt'
            ))
        if connection.wifi is not None:
            device.sensors.append(SensorZONT(
                id='wifi_rssi',
                name='Wi-Fi',
                type=TypeOfSensor.SIGNAL_STRENGTH,
                status=StateOfSensor.OK,
                value=connection.wifi.rssi,
                unit='дБм'
            ))
        if connection.gsm is not None:
            device.sensors.append(SensorZONT(
                id='gsm_level',
                name='GSM',
                type=TypeOfSensor.SIGNAL_LEVEL,
                status=StateOfSensor.OK,
                value=connection.gsm.level,
                unit='%'
            ))

    def get_device(self, device_id: int) -> DeviceZONT | None:
        """Получить устройство по его id"""
        return next(
            (device for device in self.data.devices if device.id == device_id),
            None
        )

    def get_device_old(self, device_id: int) -> DeviceZontOld | None:
        """Получить устройство по его id для старого API"""
        return next(
            (device for device in self.data_old.devices
             if device.id == device_id),
            None
        )

    def get_sensor(
            self, device_id: int, sensor_id: int | str
    ) -> SensorZONT | None:
        """Получить сенсор по его id и id устройства"""
        device = self.get_device(device_id)
        return next(
            (sensor for sensor in device.sensors if sensor.id == sensor_id),
            None
        )

    @staticmethod
    def get_circuit(
            device: DeviceZONT, circuit_id: int
    ) -> CircuitZONT | None:
        """Получить контур отопления по его id и id устройства"""
        return next(
            (circuit for circuit in device.circuits
             if circuit.id == circuit_id), None
        )

    @staticmethod
    def get_guard_zone(
            device: DeviceZONT, guard_zone_id: int
    ) -> GuardZoneZONT | None:
        """Получить охранную зону по её id и id устройства"""
        return next(
            (guard_zone for guard_zone in device.guard_zones
             if guard_zone.id == guard_zone_id), None
        )

    @staticmethod
    def need_repeat_update(state_guard_zone: GuardState) -> bool:
        values = (GuardState.ENABLING, GuardState.DISABLING)
        if state_guard_zone in values:
            return True
        return False

    @staticmethod
    def get_state_guard_zone_for_ha(
            guard_zone: GuardZoneZONT
    ) -> AlarmControlPanelState:
        """Получить статус охранной зоны"""
        if guard_zone.alarm:
            return AlarmControlPanelState.TRIGGERED
        match guard_zone.state:
            case GuardState.UNKNOWN:
                return STATE_UNAVAILABLE
            case GuardState.DISABLED:
                return AlarmControlPanelState.DISARMED
            case GuardState.ENABLED:
                return AlarmControlPanelState.ARMED_AWAY
            case GuardState.DISABLING:
                return AlarmControlPanelState.DISARMING
            case GuardState.ENABLING:
                return AlarmControlPanelState.ARMING
            case _:
                raise StateGuardError(
                    f'Неизвестный статус охранной зоны: {guard_zone.state}'
                )

    @staticmethod
    def get_heating_mode_by_id(
            device: DeviceZONT, heating_mode_id: int
    ) -> HeatingModeZONT | None:
        """Получить name отопительного режима по его id"""
        return next(
            (heating_mode for heating_mode in device.modes
             if heating_mode.id == heating_mode_id), None
        )

    @staticmethod
    def get_heating_mode_by_name(
            device: DeviceZONT, heating_mode_name: str
    ) -> HeatingModeZONT | None:
        """Получить id отопительного режима по его name"""
        return next(
            (heating_mode for heating_mode in device.modes
             if heating_mode.name == heating_mode_name), None
        )

    @staticmethod
    def get_names_heating_mode(
            heating_modes: list[HeatingModeZONT], circuit: CircuitZONT
    ) -> list[str]:
        """Возвращает список названий отопительных режимов для контура."""
        names_heating_mode = []
        for heating_mode in heating_modes:
            if circuit.id in heating_mode.can_be_applied:
                names_heating_mode.append(heating_mode.name)
        return names_heating_mode

    @staticmethod
    def _validate_min_max_values_temp(min_temp, max_temp) -> bool:
        if not (isinstance(min_temp, float) and isinstance(max_temp, float)):
            return False
        if min_temp < 0 and max_temp > 90:
            return False
        return True

    def get_min_max_values_temp(
           self, circuit: CircuitZONT) -> tuple[float, float]:
        """
        Функция для получения максимальной и минимальной температур
        по контуру отопления.
        """
        val_min = circuit.min
        val_max = circuit.max
        if self._validate_min_max_values_temp(val_min, val_max):
            return val_min, val_max
        _LOGGER.warning(f'Не удалось получить пределы регулировки температуры'
                        f' для контура: "{circuit.name}". Значения взяты'
                        f' исходя из названия контура.')
        circuit_name = circuit.name
        val_min, val_max = MIN_TEMP_AIR, MAX_TEMP_AIR
        circuit_name = circuit_name.lower().strip()
        if any([x in circuit_name for x in MATCHES_GVS]):
            val_min, val_max = MIN_TEMP_GVS, MAX_TEMP_GVS
        elif any([x in circuit_name for x in MATCHES_FLOOR]):
            val_min, val_max = MIN_TEMP_FLOOR, MAX_TEMP_FLOOR
        elif any([x in circuit_name for x in MATCHES_HEATING]):
            val_min, val_max = MIN_TEMP_HEATING, MAX_TEMP_HEATING
        return val_min, val_max

    def get_status_control(
            self, device_id: int, status_id: int) -> StatusZONT:
        device = self.get_device(device_id)
        return next((status for status in device.controls.statuses if
                     (status.id == status_id)), None)

    def get_toggle_button(
            self, device_id: int, toggle_button_id: int) -> ToggleButtonsZONT:
        device = self.get_device(device_id)
        return next(
            (toggle_button for toggle_button in device.controls.toggle_buttons
             if (toggle_button.id == toggle_button_id)), None)

    @check_send_command
    async def set_target_temperature(
            self, device: DeviceZONT, circuit: CircuitZONT,
            target_temp: float
    ) -> ClientResponse:
        """Отправка команды на установку нужной температуры в контуре."""
        _LOGGER.info(f'Отправлена уставка температуры на {target_temp}')
        return await self.manager.request(
            method='POST',
            path=f'{ZONT_API_URL}devices/{device.id}/circuits/'
                 f'{circuit.id}/actions/target-temp',
            json={'target_temp': target_temp},
            headers=self.headers
        )

    @check_send_command
    async def set_heating_mode(
            self, device: DeviceZONT, circuit: CircuitZONT,
            heating_mode_id: int
    ) -> ClientResponse:
        """Отправка команды на установку нужного режима для контура."""
        return await self.manager.request(
            method='POST',
            path=f'{ZONT_API_URL}devices/{device.id}/modes/'
                 f'{heating_mode_id}/actions/activate',
            json={'circuit_id': circuit.id},
            headers=self.headers
        )

    @check_send_command
    async def set_heating_mode_v1(
            self, device: DeviceZONT, circuit: CircuitZONT,
            heating_mode_id: int
    ) -> ClientResponse:
        """Отправка команды на установку нужного режима для контура."""
        _LOGGER.debug(f'Sending command to API v1 for {device.name}')
        response = await self.manager.request(
            method='POST',
            path=URL_SEND_COMMAND_ZONT_OLD,
            json={
                'device_id': device.id,
                'command_name': 'SelectHeatingModeForCircuit',
                'object_id': circuit.id,
                'command_args': {'mode_id': heating_mode_id},
                'request_time': 1000,
                'is_guaranteed': True
            },
            headers=self.headers
        )
        _LOGGER.debug(await response.text())
        return response

    @check_send_command
    async def set_heating_mode_all_circuits(
            self, device: DeviceZONT, heating_mode: HeatingModeZONT
    ) -> ClientResponse:
        """Отправка команды на установку нужного режима для всех контуров."""
        return await self.manager.request(
            method='POST',
            path=f'{ZONT_API_URL}devices/{device.id}/modes/'
                f'{heating_mode.id}/actions/activate',
            json={},
            headers=self.headers
        )

    @check_send_command
    async def switch_button(
            self, device: DeviceZONT,
            button: ToggleButtonsZONT | ButtonZONT,
            command: bool,
    ) -> ClientResponse:
        """Отправка команды на установку нужной температуры в контуре."""
        return await self.manager.request(
            method='POST',
            path=f'{ZONT_API_URL}devices/{device.id}/controls/'
                 f'{button.id}/actions/trigger',
            json={'target_state': command},
            headers=self.headers
        )

    @check_send_command
    async def toggle_alarm(
            self, device: DeviceZONT, guard_zone: GuardZoneZONT,
            command: bool
    ) -> ClientResponse:
        """Отправка команды на изменение состояния охранной зоны."""
        return await self.manager.request(
            method='POST',
            path=f'{ZONT_API_URL}devices/{device.id}/guard-zones/'
                 f'{guard_zone.id}/actions/activate',
            json={
                'zone_id': guard_zone.id,
                'enable': command
            },
            headers=self.headers
        )
