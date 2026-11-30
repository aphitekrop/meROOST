"""Chess rules and results are authoritative on the server."""
from datetime import datetime, timedelta, timezone
from typing import Literal
from uuid import uuid4
import chess
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update
from app.deps import DB, CurrentUser
from app.models import ChessMatch, Follow, GameResult, User
from app.schemas import DirectCreate, MessageCreate, UserPublic
from app.services import notifications
from app.services.privacy import is_blocked
from app.services.ratelimit import per_user
from app.realtime import manager

router = APIRouter(prefix="/chess", tags=["Шахматы"])
EMOJIS = ("👋", "😊", "🤔", "😮", "👏", "🔥", "🤝", "👍", "❤️", "😂")

class Invite(BaseModel):
    username: str = Field(min_length=3, max_length=32)
    color: Literal["white", "black"]

class Play(BaseModel):
    uci: str = Field(pattern=r"^[a-h][1-8][a-h][1-8][qrbn]?$")
    version: int = Field(ge=0)

class Action(BaseModel):
    action: Literal["accept", "decline", "cancel", "resign", "offer_draw", "accept_draw", "reject_draw", "claim_draw"]

class Reaction(BaseModel):
    emoji: str = Field(max_length=8)


def now():
    return datetime.now(timezone.utc)


def aware(value):
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def board_for(game):
    board = chess.Board()
    for move in game.moves:
        board.push_uci(move)
    return board


async def match(db, me, game_id, lock=False):
    query = select(ChessMatch).where(ChessMatch.id == game_id)
    if lock:
        query = query.with_for_update()
    game = await db.scalar(query)
    if not game or me.id not in (game.white_id, game.black_id):
        raise HTTPException(404, "Партия не найдена")
    if lock:
        await db.execute(update(ChessMatch).where(ChessMatch.id == game_id).values(id=game_id))
        await db.refresh(game)
    return game


async def available(db, me, game):
    peer = await db.get(User, game.black_id if me.id == game.white_id else game.white_id)
    if not peer or peer.is_banned or await is_blocked(db, me.id, peer.id):
        raise HTTPException(403, "Соперник недоступен. Партия приостановлена")
    return peer


async def output(db, game, me):
    board = board_for(game)
    white, black = await db.get(User, game.white_id), await db.get(User, game.black_id)
    expired = game.status == "pending" and now() - aware(game.created_at) > timedelta(days=7)
    return dict(id=game.id, creator_id=game.creator_id, white=UserPublic.model_validate(white),
        black=UserPublic.model_validate(black), status="expired" if expired else game.status,
        fen=board.fen(), moves=game.moves, version=len(game.moves), turn="white" if board.turn else "black",
        legal_moves=[m.uci() for m in board.legal_moves] if game.status == "active" else [],
        check=board.is_check(), result=game.result, draw_by=game.draw_by,
        termination=("checkmate" if board.is_checkmate() else "resignation" if game.result in ("1-0","0-1") else "draw") if game.status == "finished" else None,
        can_claim_draw=board.can_claim_draw() and me.id == (game.white_id if board.turn else game.black_id) if game.status == "active" else False,
        emoji=game.emoji if game.emoji and now().timestamp() - game.emoji.get("at", 0) < 8 else None,
        expires_at=aware(game.created_at)+timedelta(days=7), test_mode=False)


async def broadcast(game):
    await manager.send_to_users([game.white_id, game.black_id], {"type":"chess", "id":game.id})


async def finish(db, game, result):
    game.status, game.result, game.draw_by = "finished", result, None
    for uid, color in ((game.white_id, "white"), (game.black_id, "black")):
        winner = (result == "1-0" and color == "white") or (result == "0-1" and color == "black")
        db.add(GameResult(user_id=uid, run_id=game.id, game="chess", outcome="won" if winner else "draw" if result == "1/2-1/2" else "lost",
            points=100 if winner else 0, details={"level":"hard" if board_for(game).is_checkmate() else "normal", "verified":True}))
    await db.flush()
    from app.services.game_achievements import evaluate
    for uid in (game.white_id, game.black_id):
        await evaluate(db, await db.get(User, uid))


@router.get("")
async def listing(db: DB, me: CurrentUser):
    games = await db.scalars(select(ChessMatch).where((ChessMatch.white_id == me.id)|(ChessMatch.black_id == me.id)).order_by(ChessMatch.updated_at.desc()).limit(50))
    return [await output(db, g, me) for g in games]


@router.post("", status_code=201, dependencies=[per_user("new_chat")])
async def invite(data: Invite, db: DB, me: CurrentUser):
    peer = await db.scalar(select(User).where(User.username == data.username.lower()))
    if not peer or peer.id == me.id or peer.is_banned or await is_blocked(db, me.id, peer.id):
        raise HTTPException(403, "Нельзя пригласить этого пользователя")
    for a,b in ((me.id,peer.id),(peer.id,me.id)):
        if not await db.get(Follow,(a,b)):
            raise HTTPException(403, "Приглашать можно только взаимных друзей")
    await db.execute(update(User).where(User.id == me.id).values(id=User.id))
    count = await db.scalar(select(func.count()).select_from(ChessMatch).where(ChessMatch.creator_id==me.id, ChessMatch.status.in_(("pending","active")), ChessMatch.created_at >= now()-timedelta(days=7)))
    if count >= 20:
        raise HTTPException(409, "Сначала завершите или отмените предыдущие приглашения и партии")
    duplicate = await db.scalar(select(ChessMatch.id).where(ChessMatch.creator_id==me.id, ChessMatch.status=="pending", ((ChessMatch.white_id==peer.id)|(ChessMatch.black_id==peer.id)), ChessMatch.created_at >= now()-timedelta(days=7)))
    if duplicate:
        raise HTTPException(409, "Приглашение этому другу уже отправлено")
    from app.routers.messenger import open_direct, send_message
    conversation = await open_direct(DirectCreate(username=peer.username), me, db)
    game = ChessMatch(id=str(uuid4()), creator_id=me.id, white_id=me.id if data.color=="white" else peer.id,
        black_id=peer.id if data.color=="white" else me.id, status="pending", moves=[])
    db.add(game)
    await db.flush()
    await send_message(conversation.id, MessageCreate(text=f"Приглашаю вас сразиться со мной!\n/games/chess/{game.id}"), me, db)
    n=await notifications.notify(db,user_id=peer.id,actor_id=me.id,type="chess")
    if n:
        n.gift_payload={"id":game.id}
    await db.commit()
    await notifications.deliver(db,n)
    await broadcast(game)
    return await output(db,game,me)


@router.get("/{game_id}")
async def get_match(game_id: str, db: DB, me: CurrentUser):
    game = await match(db,me,game_id)
    await available(db,me,game)
    return await output(db,game,me)


@router.post("/{game_id}/action")
async def action(game_id: str, data: Action, db: DB, me: CurrentUser):
    game=await match(db,me,game_id,True)
    if data.action not in ("cancel","decline","resign"):
        await available(db,me,game)
    if game.status=="pending":
        if now()-aware(game.created_at)>timedelta(days=7):
            raise HTTPException(409,"Приглашение истекло")
        if data.action=="accept" and me.id != game.creator_id:
            game.status="active"
        elif data.action=="decline" and me.id != game.creator_id:
            game.status="declined"
        elif data.action=="cancel" and me.id == game.creator_id:
            game.status="cancelled"
        else:
            raise HTTPException(409,"Это действие недоступно")
    elif game.status=="active":
        if data.action=="resign":
            await finish(db,game,"0-1" if me.id==game.white_id else "1-0")
        elif data.action=="offer_draw":
            if game.draw_by:
                raise HTTPException(409,"Предложение ничьей уже отправлено")
            game.draw_by=me.id
        elif data.action=="accept_draw" and game.draw_by and game.draw_by != me.id:
            await finish(db,game,"1/2-1/2")
        elif data.action=="reject_draw" and game.draw_by and game.draw_by != me.id:
            game.draw_by=None
        elif data.action=="claim_draw" and me.id == (game.white_id if board_for(game).turn else game.black_id) and board_for(game).can_claim_draw():
            await finish(db,game,"1/2-1/2")
        else:
            raise HTTPException(409,"Это действие недоступно")
    else:
        raise HTTPException(409,"Партия уже завершена")
    game.updated_at=now()
    await db.commit()
    if data.action == "decline":
        try:
            await refusal_message(db, me, game.creator_id)
        except Exception:
            import logging
            logging.getLogger(__name__).exception("Could not deliver chess refusal")
            await db.rollback()
            game = await match(db, me, game_id)
    await broadcast(game)
    return await output(db,game,me)


@router.post("/{game_id}/move")
async def move(game_id: str, data: Play, db: DB, me: CurrentUser):
    game=await match(db,me,game_id,True)
    await available(db,me,game)
    board=board_for(game)
    if game.status!="active" or len(game.moves)!=data.version:
        raise HTTPException(409,"Позиция изменилась. Обновите партию")
    if me.id != (game.white_id if board.turn else game.black_id):
        raise HTTPException(403,"Сейчас ход соперника")
    try:
        m=chess.Move.from_uci(data.uci)
    except ValueError:
        raise HTTPException(422,"Недопустимый ход")
    if m not in board.legal_moves:
        raise HTTPException(422,"Недопустимый ход")
    board.push(m)
    game.moves=[*game.moves,data.uci]
    if game.draw_by != me.id:
        game.draw_by=None
    game.updated_at=now()
    if (outcome:=board.outcome()) is not None:
        await finish(db,game,outcome.result())
    await db.commit()
    await broadcast(game)
    return await output(db,game,me)


@router.post("/{game_id}/emoji", dependencies=[per_user("message")])
async def emoji(game_id: str, data: Reaction, db: DB, me: CurrentUser):
    game=await match(db,me,game_id,True)
    await available(db,me,game)
    if game.status!="active" or data.emoji not in EMOJIS:
        raise HTTPException(422,"Эмодзи недоступен")
    if game.emoji and game.emoji.get("user_id")==me.id and now().timestamp()-game.emoji.get("at",0)<2:
        raise HTTPException(429,"Подождите пару секунд")
    game.emoji={"user_id":me.id,"emoji":data.emoji,"at":now().timestamp()}
    await db.commit()
    await broadcast(game)
    return await output(db,game,me)


async def refusal_message(db, me, creator_id):
    """One controlled status message per declined match; never penalize refusal as spam."""
    from app.models import Conversation, ConversationMember, Message
    from app.services.messenger import direct_key, MESSAGE_LOAD, message_out
    from app.services.privacy import message_permission
    from app.routers.messenger import _push_message
    peer = await db.get(User, creator_id)
    if not peer or await message_permission(db, me, peer):
        return
    conversation = await db.scalar(select(Conversation).where(Conversation.direct_key == direct_key(me.id, creator_id)))
    if not conversation:
        return
    message = Message(conversation_id=conversation.id, sender_id=me.id, text="Приглашение в шахматы отклонено.")
    db.add(message)
    await db.flush()
    conversation.last_message_at = message.created_at
    member = await db.get(ConversationMember, (conversation.id, me.id))
    if member:
        member.last_read_message_id = message.id
    await db.commit()
    message = await db.scalar(select(Message).where(Message.id == message.id).options(*MESSAGE_LOAD).execution_options(populate_existing=True))
    payload = message_out(message).model_dump(mode="json")
    members = (await db.execute(select(ConversationMember.user_id, ConversationMember.muted).where(ConversationMember.conversation_id == conversation.id))).all()
    for user_id, muted in members:
        await manager.send_to_user(user_id, {"type":"message", "message":payload, "muted":muted})
    await _push_message(db, conversation, me, message, [uid for uid, muted in members if uid != me.id and not muted])
