# From DISTA-Flow to DISTA27

The TDK asked two separate questions in chapter IV. How does changing train
separation affect delay propagation? How much does dispatch add under the same
separation rule? The distinction matters. A dispatcher should be compared with
a transparent reference rule on the same timetable, with identical constraints
and disturbances. The thesis results are historical findings, never targets
for tuning this model.

## What changes and why

| Issue in the earlier design (chapters V, VI and VIII.4) | Decision for this study |
| --- | --- |
| Weekly flags and trips from different validity periods can mix. A shared departure time is a poor duplicate key. | Use a particular service date and retain GTFS trip identities. |
| Independent one-way corridors miss joining, branching and opposite-direction traffic. Totals can count the same trip more than once. | Simulate the day's trains together. Report a train once at its last observed stop. |
| A fast service can skip stops that define the route for a local. | Separate published calls from inferred passing times and expose the inference. |
| One InterCity profile, a universal block length and an extra fixed-only penalty influence the comparison. | Use labelled passenger service classes, expose block assumptions, change one rule at a time. |
| Delays carry forward without timetable recovery. Clipping them at 30 minutes can break separation. | Permit only explicit run and dwell recovery. Keep long queues visible. |
| One random shock can obscure simultaneous disruption and pre-existing model conflicts. | Support repeatable interventions and compare with an undisturbed run under each rule. |
| A learned policy can receive credit for impossible early departures. | Establish a feasible, inspectable dispatch baseline before training a new policy. |

The [block layout](signalling.md) can be varied separately from signalling.
Compare two fixed layouts with `--factor blocks`. Compare fixed versus moving
separation with `--factor signal`. This distinction addresses the uniform
3 km limitation in sections 5.4.2 and 8.4 of the TDK.

## Publication boundary

GTFS describes what passengers can book or see in the timetable. It leaves out
most track, signal, trainset and control information. A good fit to scheduled
times says little about accuracy under disturbance. Delay minutes here are
**train-minutes**. Passenger effects require load and transfer data.

Use dated infrastructure and observed running records to validate selected
lines before extrapolating. Keep calibration and evaluation dates separate.
Report sample size, uncertainty, missing data and sensitivity to infrastructure
and recovery assumptions. A significant paired simulation result alone cannot
establish an operational benefit for MÁV or the safety of a signalling system.
