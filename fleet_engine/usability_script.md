# Usability Test Script — Public Bus Fleet Health Co-Pilot (Prototype)

> **Note:** Conduct on **synthetic data** only. Ask participants to think aloud. Do **not** guide them unless they are stuck for more than 60 seconds.

## Participant Info (Pseudonymous Only)
- **Participant code:** `P-__` (never record full name)
- **Role group:** Driver / Mechanic / Depot Manager
- **Language used:** English / Telugu
- **Device:** Phone / Tablet / Laptop

## 5 Core Tasks

| # | Role | Task Prompt (read verbatim) | Success Criterion | Time (sec) | Clicks | Where did they get stuck? |
| :-: | :--- | :--- | :--- | ---: | ---: | :--- |
| 1 | Driver | "Your bus has a flat rear-left outer tyre. Pick your role and send a report to the depot." | Reaches confirmation screen `"The depot has been informed"` with reference number | | | |
| 2 | Driver | "Check whether the depot has seen or resolved your report." | Sees the live status line (`Received` / `Backup being arranged` / `Resolved`) | | | |
| 3 | Mechanic | "Find the most urgent bus to check today and explain in your own words why it was flagged." | Opens top bus from **Buses to Check Today**, reads Health Card & top-3 meter sentence | | | |
| 4 | Mechanic | "Record that you decided to send that bus for repair today with inspection result 'Problem found'." | Saves decision under **What did you decide?** and sees it under **Previous decisions** | | | |
| 5 | Manager | "Open the list of open incidents and identify the nearest spare bus recommended for dispatch (without actually promising an arrival time)." | Opens **Incidents**, selects an incident pin/row, reads suggested spare backup bus | | | |

## Post-Test Debrief Questions
1. Which word or button was confusing?
2. Could you tell the status without relying on colour?
3. What single change would make this faster during a busy morning shift?
