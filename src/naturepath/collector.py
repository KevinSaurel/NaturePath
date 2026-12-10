"""Run the persistent station with the acquisition CLI options."""
import logging
import sqlite3
from pathlib import Path
from uuid import uuid4

from .acquisition import acquisition_parser, check_config, run
from .classification import AdcDomains
from .health import configured_monitor
from .mqtt import mqtt_output
from .trail import trail_summary
from .storage import Database, Retention, persist


def cycle_writer(database, retention, publish=None, health_monitor=None):
    monitor = health_monitor if health_monitor is not None else configured_monitor(database)

    def save(sample, result):
        sample_id = uuid4().hex
        if publish is not None:
            publish(dict(sample=dict(sample, sample_id=sample_id),
                         classification=dict(result, sample_id=sample_id, classification_id=sample_id)))
        try:
            persist(database, sample, result, retention, sample_id=sample_id)
            write_ok = True
        except (sqlite3.Error, OSError, ValueError) as exc:
            write_ok = False
            logging.error('Cycle %s persistence failed: %s', sample['timestamp'], exc)
        try:
            if monitor is not None:
                monitor.record_collector_heartbeat(sample, write_ok=write_ok)
        except Exception as exc:
            logging.warning('Collector health recording failed: %s', exc)
    return save


# Synthetic ranges are trusted only for the exact development profile.
SIMULATION_DOMAINS = AdcDomains(
    profile_sha256='6cffc992e148a41d270ae52a660189ea84d42e11d118b3fdf33ac93280fae48b',
    soil_bands_raw=((800, 1000), (1600, 2000), (2500, 3000)),
    water_bands_raw=((250, 400), (3400, 3600)),
)


def main(argv=None):
    parser = acquisition_parser(__doc__)
    parser.add_argument('--feedback', choices=('live', 'demo'), default='live',
                        help='Visitor output source (independent of acquisition mode)')
    args = parser.parse_args(argv)
    try:
        check_config(args.interval, args.node_id)
        database = Database.from_env()
        retention = Retention.from_env()
    except ValueError as exc:
        parser.error(str(exc))
    args.simulate = database.mode == 'simulation'
    args.visitor_feedback = True
    if args.profile is None:
        args.profile = Path('docs/examples/simulation-profile.json' if args.simulate
                            else 'docs/evidence/np-07/profile.json')
    try:
        with mqtt_output() as publish:
            return run(args, None, save=cycle_writer(database, retention, publish),
                       recorded_summary=(lambda: trail_summary(database)) if args.feedback == 'demo' else None,
                       adc_domains=SIMULATION_DOMAINS if args.simulate else None)
    except ValueError as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    raise SystemExit(main())