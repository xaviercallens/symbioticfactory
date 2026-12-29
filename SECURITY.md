# Reporting a safety or security problem

This project publishes designs for high-pressure vessels, a pyrolysis kiln, a
chemical reduction that produces carbon monoxide, and firmware that switches
mains-powered heaters. A mistake in any of those can injure or kill someone who
follows it. **Safety reports are handled here with the same priority as security
reports, and by the same private route.**

## Report privately if the problem could hurt someone before it is fixed

Use GitHub's private vulnerability reporting:
**[Report a vulnerability](https://github.com/xaviercallens/symbioticfactory/security/advisories/new)**
(the Security tab → Report a vulnerability). That channel is private to the
maintainer until an advisory is published.

Please use the private route — not a public issue — for:

* **A build instruction that is dangerous as written.** A pressure rating that
  is too low, a missing relief path, a chemical incompatibility, an electrical
  fault that could energise a chassis, a ventilation assumption that does not
  hold.
* **A firmware fault with a physical consequence.** Anything that could leave a
  heater, a pump or a valve in an uncontrolled state — a watchdog that does not
  fire, an interlock that can be bypassed, a control loop wired backwards.
* **A procedure that produces a toxic or flammable atmosphere** in a space the
  documents describe as occupied.
* **Credentials, keys or private data** committed to this repository.

Include the file and line, what a reader would do if they followed it, and what
the consequence is. If you have measured something — a pressure, a temperature,
a gas concentration — include the raw figure and how you measured it.

## What happens next

The maintainer will acknowledge the report and, where the problem is confirmed,
either correct the document or withdraw the protocol. Withdrawal is a real
outcome here and has happened: the garage-scale carbon-monoxide build was
withdrawn on safety grounds, and the record of *why* is kept in
[SAFETY.md](SAFETY.md) §2 rather than deleted. Expect the same treatment —
a correction that says plainly what was wrong, not a quiet edit.

There is no bug bounty. This is an unfunded exploratory project.

## Report publicly if it is a wrong number, not a hazard

A figure the code does not support, a stale report, a citation that does not say
what it is cited for — open a **public issue**. Those are not security problems
and the project wants them in the open; see the *modelling disagreement* issue
template.

## Scope

In scope: everything in this repository, including the design documents, the
synthesis protocols, the ESP32 firmware and the digital twin.

Out of scope: GitHub itself, and any build a third party has made from these
documents. **Nothing here has been built or validated by this project.** The
authors accept no liability — see [SAFETY.md](SAFETY.md).
