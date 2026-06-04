import logging
import math
from typing import Optional
from core.config_loader import config


def compute_lot_size_top(engine_obj, symbol_name: str, risk_distance_price: float, risk_percent: float) -> Optional[float]:
    """Compute lot size from broker tick model.

    Primary formula:
      loss_per_lot = (SL_distance_price / tick_size) * tick_value
      lot_size = (Balance * Risk%) / loss_per_lot

    Uses centralized config for guards: `max_lot_cap`, `min_stop_points`.
    Returns a floored/normalized lot value or None if calculation is unsafe.
    """
    try:
        if risk_distance_price is None or float(risk_distance_price) == 0:
            logging.warning('Lot calc failed: invalid risk_distance_price=%s for %s', risk_distance_price, symbol_name)
            return None

        # load config
        try:
            cfg = config.load()
            risk_cfg = cfg.get('risk', {}) if cfg else {}
            max_cap = float(risk_cfg.get('max_lot_cap', 1.0))
            min_stop_points = int(risk_cfg.get('min_stop_points', 10))
        except Exception:
            max_cap = 1.0
            min_stop_points = 10

        # ensure minimum stop distance in price units
        try:
            point = None
            if hasattr(engine_obj, 'get_symbol_point'):
                try:
                    point = engine_obj.get_symbol_point(symbol_name)
                except Exception:
                    point = None
            if point is not None:
                min_stop_price = float(point) * float(min_stop_points)
                if abs(float(risk_distance_price)) < min_stop_price:
                    logging.error('Lot calc aborted: risk_distance_price (%s) < min_stop_price (%s) for %s', risk_distance_price, min_stop_price, symbol_name)
                    return None
        except Exception:
            logging.exception('Failed minimum stop check for %s', symbol_name)

        # account balance
        try:
            bal = engine_obj.get_account_balance()
        except Exception:
            bal = None
        if bal is None:
            logging.warning('Lot calc failed: account balance unavailable for %s', symbol_name)
            return None

        # risk amount (risk_percent expected as percent e.g. 1.0 for 1%)
        try:
            risk_amount = float(bal) * (float(risk_percent) / 100.0)
        except Exception:
            logging.exception('Invalid risk percent %s', risk_percent)
            return None

        # obtain tick value/tick size and symbol volume-step/min/contract_size
        info = None
        try:
            info = engine_obj.get_symbol_info(symbol_name)
        except Exception:
            info = None

        tick_val = None
        tick_size = None
        point = None
        volume_step = None
        digits = None
        volume_min = None
        contract_size = None

        if info and isinstance(info, dict):
            tick_val = info.get('tick_value') or info.get('tickval')
            tick_size = info.get('tick_size')
            point = info.get('point')
            for k in ('volume_step', 'lot_step', 'step', 'min_volume'):
                v = info.get(k)
                if v is not None:
                    try:
                        volume_step = float(v)
                        break
                    except Exception:
                        volume_step = None
            try:
                dval = info.get('digits')
                if dval is not None:
                    digits = int(dval)
            except Exception:
                digits = None
            volume_min = info.get('volume_min') or info.get('lot_min')
            contract_size = info.get('contract_size') or info.get('contract')

        if tick_val is None and hasattr(engine_obj, 'get_symbol_tick_value'):
            try:
                tick_val = engine_obj.get_symbol_tick_value(symbol_name)
            except Exception:
                tick_val = None

        # try computing tick value from contract_size * point
        if tick_val is None:
            try:
                if point is None and hasattr(engine_obj, 'get_symbol_point'):
                    try:
                        point = engine_obj.get_symbol_point(symbol_name)
                    except Exception:
                        point = None
                if contract_size is not None and point is not None:
                    tick_val = float(contract_size) * float(point)
            except Exception:
                tick_val = None

        if tick_val is None:
            logging.error('Cannot compute lot size: Tick Value missing for %s. Trade skipped for safety.', symbol_name)
            return None
        try:
            tick_val = float(tick_val)
            if tick_val == 0:
                logging.error('Cannot compute lot size: Tick Value is zero for %s. Trade skipped for safety.', symbol_name)
                return None
        except Exception:
            logging.exception('Failed converting tick_val for %s; aborting lot calculation for safety', symbol_name)
            return None

        # use absolute SL distance for volume math (negative SL distances should be treated the same)
        try:
            abs_distance = abs(float(risk_distance_price))
        except Exception:
            logging.exception('Invalid risk_distance_price %s', risk_distance_price)
            return None

        # Correct loss-per-lot estimation:
        # loss_per_lot = (price_distance / tick_size) * tick_value
        # Fallback (legacy) when tick_size unavailable: price_distance * tick_value
        try:
            if tick_size is not None and float(tick_size) > 0:
                loss_per_lot = (abs_distance / float(tick_size)) * float(tick_val)
            else:
                loss_per_lot = abs_distance * float(tick_val)
        except Exception:
            logging.exception('Failed to compute loss_per_lot for %s', symbol_name)
            return None

        if loss_per_lot is None or float(loss_per_lot) <= 0:
            logging.warning(
                'Lot calc failed: invalid loss_per_lot=%s for %s (distance=%s tick_val=%s tick_size=%s)',
                loss_per_lot, symbol_name, abs_distance, tick_val, tick_size
            )
            return None

        raw_volume = risk_amount / float(loss_per_lot)
        logging.info(
            'Lot calc for %s: balance=%s risk_amount=%s risk_distance=%s tick_val=%s tick_size=%s loss_per_lot=%s raw_volume=%s',
            symbol_name, bal, risk_amount, risk_distance_price, tick_val, tick_size, loss_per_lot, raw_volume
        )

        if raw_volume is None or raw_volume <= 0:
            logging.warning('Lot calc failed: raw_volume invalid (%s) for %s', raw_volume, symbol_name)
            return None

        # floor to volume_step if available
        candidate = None
        if volume_step and volume_step > 0:
            try:
                steps = math.floor(raw_volume / float(volume_step))
                vol = steps * float(volume_step)
                if vol <= 0:
                    logging.warning('Lot calc failed: floored vol <=0 for %s (raw_volume=%s volume_step=%s)', symbol_name, raw_volume, volume_step)
                    return None
                try:
                    if hasattr(engine_obj, 'normalize_volume'):
                        candidate = engine_obj.normalize_volume(symbol_name, vol)
                        if candidate is None:
                            candidate = float(vol)
                    else:
                        candidate = float(vol)
                except Exception:
                    candidate = float(vol)
            except Exception:
                candidate = None

        # fallback: use digits precision to floor
        if candidate is None:
            try:
                precision = 2
                if digits is not None and isinstance(digits, int) and digits >= 0:
                    precision = max(0, digits)
                factor = float(10 ** precision)
                vol = math.floor(raw_volume * factor) / factor
                if vol <= 0:
                    logging.warning('Lot calc failed: rounded vol <=0 for %s (raw_volume=%s digits=%s)', symbol_name, raw_volume, digits)
                    return None
                try:
                    if hasattr(engine_obj, 'normalize_volume'):
                        candidate = engine_obj.normalize_volume(symbol_name, vol)
                        if candidate is None:
                            candidate = float(vol)
                    else:
                        candidate = float(vol)
                except Exception:
                    candidate = float(vol)
            except Exception:
                return None

        # sanity guards
        try:
            if candidate is not None and candidate > (max_cap * 10):
                logging.critical('Sanity: computed lot %s > 10x MAX_LOT_CAP (%s) for %s. Capping to max_cap=%s', candidate, max_cap, symbol_name, max_cap)
                candidate = float(max_cap)
        except Exception:
            pass

        try:
            if candidate is not None and candidate > max_cap:
                logging.warning('Capping volume %s -> %s (MAX_LOT_CAP) for %s', candidate, max_cap, symbol_name)
                candidate = float(max_cap)
        except Exception:
            pass

        # conservative free-margin check: if engine exposes free-margin, ensure we have enough
        try:
            free_margin = None
            if engine_obj is not None and hasattr(engine_obj, 'get_account_free_margin'):
                try:
                    free_margin = float(engine_obj.get_account_free_margin())
                except Exception:
                    free_margin = None
            elif engine_obj is not None and hasattr(engine_obj, 'get_account_info'):
                try:
                    info = engine_obj.get_account_info()
                    if isinstance(info, dict):
                        free_margin = float(info.get('free_margin') or info.get('margin_free') or info.get('free'))
                except Exception:
                    free_margin = None
            # If free_margin is available and is less than the theoretical risk amount, abort
            if free_margin is not None:
                try:
                    if free_margin < float(risk_amount):
                        logging.warning('Insufficient free margin (%s) < risk_amount (%s) for %s; aborting lot calc', free_margin, risk_amount, symbol_name)
                        return None
                except Exception:
                    pass
        except Exception:
            pass

        try:
            return float(candidate) if candidate is not None else None
        except Exception:
            return None
    except Exception:
        logging.exception('risk_manager.compute_lot_size_top failed')
        return None
