from sqlalchemy import select, func
from app.models import PollVote
from app.schemas import PollOut, PollOptionOut


async def summaries(db, posts, viewer):
    polls = {p.id: p.poll for p in posts if p.poll is not None}
    if not polls:
        return {}
    rows = (
        await db.execute(
            select(PollVote.post_id, PollVote.option_index, func.count())
            .where(PollVote.post_id.in_(polls))
            .group_by(PollVote.post_id, PollVote.option_index)
        )
    ).all()
    counts = {(pid, option): n for pid, option, n in rows}
    own = {}
    if viewer:
        own = dict(
            (
                await db.execute(
                    select(PollVote.post_id, PollVote.option_index).where(
                        PollVote.post_id.in_(polls), PollVote.user_id == viewer.id
                    )
                )
            ).all()
        )
    authors = {p.id: p.author_id for p in posts}
    return {
        pid: PollOut(
            post_id=pid,
            question=poll.question,
            options=[
                PollOptionOut(index=i, text=text, votes=counts.get((pid, i), 0))
                for i, text in enumerate(poll.options)
            ],
            total_votes=sum(counts.get((pid, i), 0) for i in range(len(poll.options))),
            my_vote=own.get(pid),
            closed=poll.closed,
            can_close=bool(viewer and viewer.id == authors[pid]),
        )
        for pid, poll in polls.items()
    }
