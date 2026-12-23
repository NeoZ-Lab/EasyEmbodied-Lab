"""Execute Fast-RUA on the remaining development evidence. Swap donors stay within the 60."""
from paths import DATA
from . import dev_vote


def run():
    dev_vote.STORE=DATA/"playground/study/dev60"
    dev_vote.PLAN=dev_vote.STORE/"dev-plan.json"
    dev_vote.run()


if __name__=="__main__":run()
