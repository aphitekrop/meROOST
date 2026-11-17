# Roost: EU hosting and GDPR launch checklist

The application code now treats the European Economic Area (EEA) as the intended hosting region. This does **not** move a running deployment by itself. Before launch, deploy the database, object storage, backups, mail delivery and logs with providers configured for the EEA, verify their actual regions, and document the providers and subprocessors in the privacy notice.

Before public launch:
- Identify the legal controller and publish its legal name, address and privacy contact.
- Sign Article 28 GDPR data-processing agreements with processors.
- Maintain a record of processing activities and a documented legitimate-interests assessment where Article 6(1)(f) is used.
- Define and implement retention periods, backup deletion and incident-response procedures.
- Review international transfers under Chapter V GDPR; check support access, telemetry, email and push providers as well as the primary server.
- Configure a valid consent flow before enabling non-essential cookies, analytics or marketing technologies.
- Decide the service's minimum age and child-consent process under applicable national law.
- Provide a process for access, rectification, erasure, restriction, portability, objection and complaints.
- Review automated moderation and provide human review/appeal where legally required.

The updated policy intentionally contains bracketed fields for facts that cannot be inferred from source code. Do not publish it until those fields are completed and the policy is reviewed by qualified EU privacy counsel.

The migration `0025_privacy_reconfirmation` is conservative: because the existing database default does not reliably prove whether a user actively chose a privacy mode, it puts existing accounts into private visibility and asks them to reconfirm on their next visit. Back up the database and test this migration on a staging copy before production.
