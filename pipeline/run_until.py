import datetime
import logging
import time

import main as pipeline_main

logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s: %(message)s')

def next_day_8am():
    now = datetime.datetime.now()
    tomorrow = now.date() + datetime.timedelta(days=1)
    return datetime.datetime.combine(tomorrow, datetime.time(hour=8, minute=0, second=0))

if __name__ == '__main__':
    end_time = next_day_8am()
    logging.info('Supervisor started; running pipeline until %s', end_time.isoformat())
    try:
        while datetime.datetime.now() < end_time:
            try:
                pipeline_main.run_once()
            except Exception:
                logging.exception('Error during pipeline run_once')
            # sleep but wake up occasionally to check end_time
            sleep_seconds = min(pipeline_main.POLL_INTERVAL, 60)
            time.sleep(sleep_seconds)
    except KeyboardInterrupt:
        logging.info('Shutdown requested by user')
    logging.info('Supervisor finished; target time reached or stopped')
