from datetime import datetime, timezone
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator
from typing import Annotated
from sqlalchemy import update, delete
from app.deps import DB, CurrentUser, OptionalUser
from app.models import PostPoll, PollVote, PollChoice
from app.schemas import PollOut
from app.services.posts import get_post
from app.services.privacy import ensure_post_visible
from app.services.polls import summaries
from app.services.achievements import insert_for

router = APIRouter(prefix="/posts", tags=["Опросы"])


class VoteIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    option_index: int | None = Field(default=None, ge=0, le=9, strict=True)
    option_indices: list[Annotated[int, Field(ge=0, le=9, strict=True)]] | None = Field(
        default=None, min_length=1, max_length=10
    )

    @model_validator(mode="after")
    def one_format(self):
        if (self.option_index is None) == (self.option_indices is None):
            raise ValueError("Передайте один вариант или список вариантов")
        if self.option_indices is not None and len(set(self.option_indices)) != len(
            self.option_indices
        ):
            raise ValueError("Варианты не должны повторяться")
        return self


async def visible(db, viewer, post_id):
    post = await get_post(db, post_id)
    if post is None:
        raise HTTPException(404, "Запись не найдена")
    await ensure_post_visible(db, viewer, post)
    if post.poll is None:
        raise HTTPException(404, "В этой записи нет опроса")
    return post


async def lock_poll(db, post):
    r = await db.execute(
        update(PostPoll).where(PostPoll.post_id == post.id).values(post_id=post.id)
    )
    if not r.rowcount:
        raise HTTPException(404, "Опрос удалён")
    await db.refresh(post.poll)


@router.get("/{post_id}/poll", response_model=PollOut)
async def read(post_id: int, db: DB, viewer: OptionalUser):
    post = await visible(db, viewer, post_id)
    return (await summaries(db, [post], viewer))[post.id]


@router.put("/{post_id}/poll/vote", response_model=PollOut)
async def vote(post_id: int, data: VoteIn, db: DB, me: CurrentUser):
    post = await visible(db, me, post_id)
    await lock_poll(db, post)
    if post.poll.closed:
        raise HTTPException(409, "Опрос уже завершён")
    indices = sorted(
        data.option_indices if data.option_indices is not None else [data.option_index]
    )
    if len(indices) > 1 and not post.poll.multiple:
        raise HTTPException(422, "В этом опросе можно выбрать только один ответ")
    if max(indices) >= len(post.poll.options):
        raise HTTPException(422, "Такого варианта нет в опросе")
    await db.execute(
        insert_for(db, PollVote)
        .values(
            post_id=post.id,
            user_id=me.id,
            option_index=indices[0],
            voted_at=datetime.now(timezone.utc),
        )
        .on_conflict_do_update(
            index_elements=["post_id", "user_id"],
            set_={
                "option_index": indices[0],
                "voted_at": datetime.now(timezone.utc),
            },
        )
    )
    await db.execute(
        delete(PollChoice).where(
            PollChoice.post_id == post.id, PollChoice.user_id == me.id
        )
    )
    db.add_all(
        [PollChoice(post_id=post.id, user_id=me.id, option_index=i) for i in indices]
    )
    await db.commit()
    return (await summaries(db, [post], me))[post.id]


@router.delete("/{post_id}/poll/vote", response_model=PollOut)
async def unvote(post_id: int, db: DB, me: CurrentUser):
    post = await visible(db, me, post_id)
    await lock_poll(db, post)
    if post.poll.closed:
        raise HTTPException(409, "Опрос уже завершён")
    await db.execute(
        delete(PollVote).where(PollVote.post_id == post.id, PollVote.user_id == me.id)
    )
    await db.commit()
    return (await summaries(db, [post], me))[post.id]


@router.post("/{post_id}/poll/close", response_model=PollOut)
async def close(post_id: int, db: DB, me: CurrentUser):
    post = await visible(db, me, post_id)
    if post.author_id != me.id:
        raise HTTPException(403, "Завершить опрос может только автор")
    await lock_poll(db, post)
    post.poll.closed = True
    await db.commit()
    return (await summaries(db, [post], me))[post.id]
