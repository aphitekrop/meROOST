import {Link} from 'react-router-dom';
import {useAuth} from '../auth.jsx';
import AchievementHub from '../components/achievements/AchievementHub.jsx';
export default function AchievementsPage(){const {me}=useAuth();return <><Link to={`/u/${me.username}?tab=achievements`} className="small">← В профиль</Link><h1>Достижения</h1><AchievementHub username={me.username}/></>;}
