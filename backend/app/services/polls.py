from sqlalchemy import select, func
from app.models import PollVote, PollChoice
from app.schemas import PollOut, PollOptionOut


async def summaries(db, posts, viewer):
    polls = {p.id: p.poll for p in posts if p.poll is not None}
    if not polls:
        return {}
    rows = (
        await db.execute(
            select(PollChoice.post_id, PollChoice.option_index, func.count())
            .where(PollChoice.post_id.in_(polls))
            .group_by(PollChoice.post_id, PollChoice.option_index)
        )
    ).all()
    counts = {(pid, option): n for pid, option, n in rows}
    totals = dict(
        (
            await db.execute(
                select(PollVote.post_id, func.count())
                .where(PollVote.post_id.in_(polls))
                .group_by(PollVote.post_id)
            )
        ).all()
    )
    own = {}
    if viewer:
        for pid, option in (
            await db.execute(
                select(PollChoice.post_id, PollChoice.option_index).where(
                    PollChoice.post_id.in_(polls), PollChoice.user_id == viewer.id
                )
            )
        ).all():
            own.setdefault(pid, []).append(option)
    authors = {p.id: p.author_id for p in posts}
    return {
        pid: PollOut(
            post_id=pid,
            question=poll.question,
            options=[
                PollOptionOut(index=i, text=text, votes=counts.get((pid, i), 0))
                for i, text in enumerate(poll.options)
            ],
            total_votes=totals.get(pid, 0),
            multiple=poll.multiple,
            my_votes=sorted(own.get(pid, [])),
            my_vote=min(own[pid]) if pid in own else None,
            closed=poll.closed,
            can_close=bool(viewer and viewer.id == authors[pid]),
        )
        for pid, poll in polls.items()
    }
