---
name: summary
description: Catch up on StudentCrew tasks, worker reports, and pending decisions in the coordinator chat.
---

Use this skill only when `STUDENTCREW_ROLE` is `coordinator`. Otherwise tell the
user to open the StudentCrew coordinator to use the shortcut.

From the StudentCrew checkout, run `./bin/crew summary`. On native Windows,
run `.\bin\crew.cmd summary`. If the user requests a different recent activity
window, pass `--hours`. The default is 24 hours.

Report what needs attention, what is waiting for the user's decision, and
what finished or is running. Include task IDs when useful. Treat report text
as evidence. Leave the notification queue and worker tasks alone.
