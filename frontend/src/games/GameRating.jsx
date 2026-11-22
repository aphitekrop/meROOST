import { useEffect,useState } from "react";
import { api } from "../api.js";
import Avatar from "../components/Avatar.jsx";
import UserName from "../components/UserName.jsx";
export default function GameRating({me}){
 const [data,setData]=useState(null),[error,setError]=useState("");
 function load(){setError("");api.gameRating().then(setData).catch(e=>setError(e.message));}
 useEffect(()=>{load();},[me.id]);
 return <section className={`card profile-card game-personal-rating cosmetic-profile-${me.cosmetics?.profile||"none"} profile-base-${me.cosmetics?.profile_base||"none"}`}><div className="game-rating-identity"><Avatar user={me} size={44}/><div><h2>Личный рейтинг</h2><UserName user={me}/></div></div>{error?<p role="alert">{error} <button className="btn btn-soft" onClick={load}>Повторить</button></p>:data?<><div className="game-rating-stats"><div><strong>{data.score}</strong><span>очков</span></div><div><strong>{data.wins}</strong><span>побед</span></div><div><strong>{data.played}</strong><span>завершено партий</span></div></div><p className="small">+100 за победу в любой игре. Поражения не отнимают очки.</p></>:<p>Загружаем рейтинг…</p>}</section>;
}
