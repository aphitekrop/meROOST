import { Link } from "react-router-dom";
import PolicyContent from "../components/PolicyContent.jsx";

// Политика конфиденциальности. Открыта без входа. Сам текст — в components/PolicyContent.jsx.
export default function PrivacyPolicyPage() {
  return (
    <div className="policy-page">
      <div className="card card-pad policy">
        <p>
          <Link to="/login">← Назад</Link>
        </p>
        <PolicyContent />
      </div>
    </div>
  );
}
