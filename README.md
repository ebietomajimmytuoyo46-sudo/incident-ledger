# incident-ledger

Builds an incident timeline and review from the evidence your tools already export, and shows whether incidents are getting better over time.

After an incident, people rebuild the timeline by hand from several tools and time zones. This does that part, so the review can be about what to change. Given one incident's evidence, it asks questions like these:

- **Earliest signal:** BackOff on Pod shop/checkout-6d8f-abcde: Back-off restarting failed container app (seen 37 times) at 09:13, 17 min before anyone noticed. Should it have raised an alert?
- **Last change before it started:** deployed v2.14.0 (9fceb02) to production at 09:07, 4 min earlier. This is a lead, not proof.

Every incident in `examples/` is invented.

## Install

Python 3.11+ is required. The tool never uses the network, so it also works offline.

```sh
pip install .
```

## Use

Each incident is a folder with an `incident.yaml` and any evidence you have. Copy one from [examples](examples) to start.

| File | How to create it |
| --- | --- |
| `kubernetes-events.json` | `kubectl get events -A -o json` |
| `cloudwatch-alarms.json` | `aws cloudwatch describe-alarm-history --history-item-type StateUpdate` |
| `github-deployments.json` | `gh api repos/OWNER/REPO/deployments` |
| `notes.csv` | Columns `time`, `who` and `note` |

Kubernetes deletes events after about an hour by default, so save them early.

```sh
incident-ledger timeline examples/2026-01-19-checkout-errors --timezone America/Toronto
incident-ledger review examples/2026-01-19-checkout-errors > review.md
incident-ledger check examples     # which reviews are unfinished?
incident-ledger trends examples    # medians per quarter, repeats and overdue actions
```

`check` exits with 1 while any review is unfinished, so it can run in CI. A file that cannot be read exits with 2.

## Design choices

- **Every time needs a time zone.** A time without one is refused. A wrong guess would move events by hours and point to the wrong cause.
- **Leads are not conclusions.** The tool names the last change before an incident, and says that it proves nothing.
- **Reviews must not blame people.** An explanation such as "human error" counts as unfinished. The useful question is why one mistake could reach production.
- **At least one action must prevent or detect a repeat.** Faster recovery alone means the same incident will come back.
- **Trends use medians, and admit small numbers.** One very long incident would distort an average. A quarter with fewer than 5 incidents is marked as too small to compare.
- **It measures time to mitigate,** which is how long users were affected, and not when the ticket was closed.

## Known limits

- It reads files and does not connect to any service.
- The check for blame looks for common phrases. It cannot judge tone.
- Event messages can contain internal names. Read a review before you share it outside your team.

## Develop

```sh
pip install -e ".[dev]"
ruff check . && mypy && pytest
```

To add a source, write a reader in `src/incident_ledger/sources.py` and add it to `READERS`.
