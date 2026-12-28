"""What the bells of Employee Monitoring say."""

ANSWERS = {
    "approved": ("Your laptop unlock was approved", "You can go on working."),
    "rejected": (
        "Your laptop unlock was rejected",
        "Talk to your manager, or ask again from the lock screen.",
    ),
}
# Alert types that ring a bell (for the person's manager and the admins), with its title. The rest
# (agent.offline, browser.other, crm.sync_failed) show on the page only.
TITLES = {
    "lock.requested": "{name}'s laptop is locked: unlock request waiting",
    "lock.escalated": "Unlock request for {name} is still waiting",
    "agent.tampered": "Monitoring on {name}'s laptop looks switched off",
    "extension.silent": "The browser extension on {name}'s laptop does not report",
}
