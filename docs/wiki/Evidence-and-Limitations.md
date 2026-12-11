# Evidence and limitations

Evidence in this project has different origins. Automated tests and simulated
responses verify software behavior. Raspberry Pi measurements and physical
observations in the reports were confirmed by the operator. They are not
independent team reproductions unless a report explicitly says so.

- [NP-07 calibration captures, profile, analysis and operator clarifications](https://github.com/KevinSaurel/NaturePath/blob/main/docs/evidence/np-07/calibration-results-2026-11-29.md)
- [NP-08 acquisition run on the Pi](https://github.com/KevinSaurel/NaturePath/blob/main/docs/evidence/np-08/pi-run.jsonl)
- [NP-09 classifier capture and versioned replay](https://github.com/KevinSaurel/NaturePath/blob/main/docs/evidence/np-09/README.md)
- [NP-10 persistence and REST validation](https://github.com/KevinSaurel/NaturePath/blob/main/docs/evidence/np-10/README.md)
- [NP-12 visitor feedback validation](https://github.com/KevinSaurel/NaturePath/blob/main/docs/evidence/np-12/validation.md)
- [NP-16 weather fallback validation](https://github.com/KevinSaurel/NaturePath/blob/main/docs/evidence/np-16/README.md)
- [NP-17 MQTT and Pi validation](https://github.com/KevinSaurel/NaturePath/blob/main/docs/evidence/np-17/README.md)
- [NP-23 recorded trail and physical feedback validation](https://github.com/KevinSaurel/NaturePath/blob/main/docs/evidence/np-23/README.md)

Calibration contains one batch per labelled condition, has no independent
between-day repeats and does not establish sensor or field accuracy. The ambient
reference was informal. The LCD backlight may remain lit at idle. The current
evidence does not establish a systemd boot service, a public Internet deployment,
or a fully independent end-to-end reproduction by a teammate.

Issue #20 requires all three team reviews and one teammate's independent setup
and execution reproduction to be recorded. These are human verification steps;
they must not be inferred from this documentation or the operator's earlier Pi
runs. See the [issue tracker](https://github.com/KevinSaurel/NaturePath/issues/20)
and record actual review/reproduction evidence before closing the issue.