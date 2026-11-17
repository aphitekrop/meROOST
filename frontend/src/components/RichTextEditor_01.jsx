import { useState } from "react";

export default function RichTextEditor({ value, onChange, placeholder }) {
  const [showHelp, setShowHelp] = useState(false);

  function insert(markdown) {
    const textarea = document.getElementById('rich-text-area');
    if (!textarea) return;
    
    const start = textarea.selectionStart;
    const end = textarea.selectionEnd;
    const text = value || "";
    const before = text.substring(0, start);
    const after = text.substring(end, text.length);
    
    onChange(before + markdown + after);
    
    // Возвращаем фокус и ставим курсор внутрь markdown
    setTimeout(() => {
      textarea.focus();
      const newPos = start + markdown.length;
      textarea.setSelectionRange(newPos, newPos);
    }, 0);
  }

  return (
    <div className="rich-editor">
      <div className="rich-toolbar">
        <button type="button" className="btn btn-soft btn-sm" onClick={() => insert("**жирный**")} title="Жирный">
          <b>B</b>
        </button>
        <button type="button" className="btn btn-soft btn-sm" onClick={() => insert("*курсив*")} title="Курсив">
          <i>I</i>
        </button>
        <button type="button" className="btn btn-soft btn-sm" onClick={() => insert("__подчёркнутый__")} title="Подчёркнутый">
          <u>U</u>
        </button>
        <button type="button" className="btn btn-soft btn-sm" onClick={() => insert("```\nкод\n```")} title="Код">
          {"</>"}
        </button>
        <button type="button" className="btn btn-soft btn-sm" onClick={() => insert("> цитата")} title="Цитата">
          {">"}
        </button>
        <button type="button" className="btn btn-soft btn-sm" onClick={() => insert("### Заголовок")} title="Заголовок">
          H
        </button>
        <button type="button" className="btn btn-soft btn-sm" onClick={() => setShowHelp(!showHelp)} title="Справка">
          ?
        </button>
      </div>
      
      {showHelp && (
        <div className="rich-help">
          <p><b>**жирный**</b> — жирный текст</p>
          <p><i>*курсив*</i> — курсив</p>
          <p><u>__подчёркнутый__</u> — подчёркнутый</p>
          <p>```код``` — моноширинный</p>
          <p>> цитата — блок цитаты</p>
          <p>### Заголовок — заголовок 3 уровня</p>
          <p>[текст](ссылка) — ссылка</p>
        </div>
      )}
      
      <textarea
        id="rich-text-area"
        className="textarea"
        rows={4}
        maxLength={4000}
        placeholder={placeholder}
        value={value}
        onChange={(e) => onChange(e.target.value)}
      />
    </div>
  );
}