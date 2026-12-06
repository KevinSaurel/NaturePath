"""Run the persistent station with the acquisition CLI options."""
import logging
import sqlite3
from pathlib import Path

from .acquisition import acquisition_parser, check_config, run
from .classification import AdcDomains
from .trail import trail_summary
from .storage import Database, Retention, persist


def cycle_writer(database, retention):
    def save(sample, result):
        try:
            persist(database, sample, result, retention)
        except (sqlite3.Error, OSError, ValueError) as exc:
            logging.error('Cycle %s persistence failed: %s', sample['timestamp'], exc)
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
    return run(args, None, save=cycle_writer(database, retention),
               recorded_summary=(lambda: trail_summary(database)) if args.feedback == 'demo' else None,
               adc_domains=SIMULATION_DOMAINS if args.simulate else None)


if __name__ == '__main__':
    raise SystemExit(main())
