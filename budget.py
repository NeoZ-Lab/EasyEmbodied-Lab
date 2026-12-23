"""Shared call allowance for complete, sequential episodes. Never consults outcome labels."""
from dataclasses import dataclass


def worst_case(choice):
    return {"S": 3, "R": 2}[choice]


def actual_cost(choice, calls):
    if choice not in (None, "R", "S") or not 0 <= calls <= 2 or (choice != "R" and calls):
        raise ValueError("Invalid intervention cost")
    return 3 if choice == "S" else calls


@dataclass
class CallBudget:
    rate: int
    episodes: int
    spent: int = 0
    paced: bool = False
    completed: int = 0

    @property
    def capacity(self):
        return self.rate*self.episodes//100

    @property
    def unlocked(self):
        # Start with at most one R, then release more credit as complete
        # adaptive episodes pass. Unused credits carry forward.
        if self.paced:
            return min(self.capacity, 2+self.completed*self.rate//100)
        return self.capacity

    def offer(self, choice, step):
        cost = worst_case(choice)
        result = dict(choice=choice, step=step, reserved=cost, accepted=self.spent+cost <= self.unlocked)
        if self.paced:
            result.update(unlocked=self.unlocked, available=self.unlocked-self.spent)
        return result

    def settle(self, offer, choice, calls):
        # The trial driver is sequential. A second offer cannot be made before
        # the previous settlement. Any unused portion is available to the next trial.
        if offer and offer != self.offer(offer["choice"], offer["step"]):
            raise ValueError("Budget changed during an episode")
        expected = offer["choice"] if offer and offer["accepted"] else None
        if expected != choice:
            raise ValueError("Executed action does not match admission")
        cost = actual_cost(choice, calls)
        after = self.spent+cost
        if not 0 <= self.completed < self.episodes or not 0 <= self.spent <= after <= self.unlocked:
            raise ValueError("Exceeded extra call budget")
        record = dict(rate=self.rate, episodes=self.episodes, capacity=self.capacity, before=self.spent,
                      offer=offer, charged=cost, after=after)
        if self.paced:
            record.update(paced=True, completed=self.completed, unlocked=self.unlocked)
        self.spent, self.completed = after, self.completed+1
        return record

    def restore(self, record, choice, calls):
        # Reject a stale or reordered record without advancing this ledger.
        trial = CallBudget(**vars(self))
        if not record or trial.settle(record["offer"], choice, calls) != record:
            raise ValueError("Mismatched call budget or episode order")
        self.spent, self.completed = trial.spent, trial.completed
