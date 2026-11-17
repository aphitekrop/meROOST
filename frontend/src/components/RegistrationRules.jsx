import { Link } from "react-router-dom";

export default function RegistrationRules({ age, setAge, accepted, setAccepted }) {
  return <>
    <label className="check-row">
      <input type="checkbox" required checked={age} onChange={(e) => setAge(e.target.checked)} />
      <span>Мне исполнилось 16 лет</span>
    </label>
    <label className="check-row">
      <input type="checkbox" required checked={accepted} onChange={(e) => setAccepted(e.target.checked)} />
      <span>Я принимаю <Link to="/terms" target="_blank" rel="noopener noreferrer">условия использования и правила сообщества</Link> и ознакомился(ась) с <Link to="/privacy-policy" target="_blank" rel="noopener noreferrer">политикой конфиденциальности</Link>.</span>
    </label>
  </>;
}
