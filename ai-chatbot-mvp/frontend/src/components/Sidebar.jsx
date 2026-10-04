import { useMemo, useState } from "react";
import { useTheme } from "../context/ThemeContext.jsx";
import Icon, { Mark } from "./Icons.jsx";

const THEME_ICON = { dark: "moon", light: "sun", system: "monitor" };
const THEME_LABEL = { dark: "Dark", light: "Light", system: "System" };

function groupConversations(list) {
  const now = new Date();
  const startToday = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
  const day = 86400000;
  const groups = [
    { label: "Today", items: [] },
    { label: "Previous 7 days", items: [] },
    { label: "Older", items: [] },
  ];
  list.forEach((c) => {
    const t = new Date(c.updated_at).getTime();
    if (t >= startToday) groups[0].items.push(c);
    else if (t >= startToday - 7 * day) groups[1].items.push(c);
    else groups[2].items.push(c);
  });
  return groups.filter((g) => g.items.length);
}

export default function Sidebar({
  conversations,
  activeId,
  view,
  onSelect,
  onNewChat,
  onDelete,
  onRename,
  user,
  onOpenProfile,
  open,
  onClose,
}) {
  const { mode, cycleTheme } = useTheme();
  const [editingId, setEditingId] = useState(null);
  const [editValue, setEditValue] = useState("");
  const groups = useMemo(() => groupConversations(conversations), [conversations]);

  function startEdit(c) {
    setEditingId(c.id);
    setEditValue(c.title || "");
  }
  function commitEdit() {
    const title = editValue.trim();
    if (editingId && title) onRename(editingId, title);
    setEditingId(null);
  }

  return (
    <>
      {open && <div className="md:hidden fixed inset-0 bg-black/40 z-30" onClick={onClose} />}
      <aside
        className={`fixed md:static inset-y-0 left-0 z-40 w-[264px] md:w-[248px] shrink-0 bg-side border-r border-line flex flex-col h-full px-3 py-3.5 gap-0.5 transition-transform md:translate-x-0 ${
          open ? "translate-x-0" : "-translate-x-full"
        }`}
        style={{ paddingTop: "max(14px, env(safe-area-inset-top))" }}
      >
        <div className="flex items-center gap-2.5 px-2 pb-3.5 font-semibold text-base text-text">
          <Mark />
          <span className="flex-1">Vexon</span>
          <button
            onClick={cycleTheme}
            title={`Theme: ${THEME_LABEL[mode]} (click to change)`}
            className="w-8 h-8 grid place-items-center rounded-lg text-subtext hover:text-text hover:bg-panel2"
          >
            <Icon name={THEME_ICON[mode]} />
            <span className="sr-only">Theme: {THEME_LABEL[mode]}</span>
          </button>
        </div>

        <button
          onClick={() => {
            onNewChat();
            onClose?.();
          }}
          className="flex items-center gap-2 border border-line bg-base text-text rounded-lg px-2.5 py-2 text-sm font-medium hover:bg-panel2"
        >
          <Icon name="plus" />
          New chat
        </button>

        <div className="flex-1 overflow-y-auto -mx-1 px-1">
          {conversations.length === 0 && (
            <p className="text-xs text-subtext px-2.5 py-4">Your conversations will show up here.</p>
          )}
          {groups.map((g) => (
            <div key={g.label}>
              <div className="text-xs text-subtext px-2.5 pt-3.5 pb-1">{g.label}</div>
              {g.items.map((c) => {
                const on = view === "chat" && activeId === c.id;
                return (
                  <div
                    key={c.id}
                    onClick={() => {
                      if (editingId === c.id) return;
                      onSelect(c.id);
                      onClose?.();
                    }}
                    onDoubleClick={() => startEdit(c)}
                    className={`group flex items-center gap-2 rounded-lg px-2.5 py-[7px] cursor-pointer text-sm ${
                      on ? "bg-panel2 text-text" : "text-text hover:bg-panel2/70"
                    }`}
                  >
                    {editingId === c.id ? (
                      <input
                        autoFocus
                        value={editValue}
                        onChange={(e) => setEditValue(e.target.value)}
                        onBlur={commitEdit}
                        onKeyDown={(e) => {
                          if (e.key === "Enter") commitEdit();
                          if (e.key === "Escape") setEditingId(null);
                        }}
                        onClick={(e) => e.stopPropagation()}
                        className="flex-1 min-w-0 bg-base border border-accent rounded-md px-2 py-0.5 text-sm text-text outline-none"
                      />
                    ) : (
                      <>
                        <span className="flex-1 truncate">{c.title || "New chat"}</span>
                        {c.is_shared && <span title="Shared" className="w-1.5 h-1.5 rounded-full bg-accent shrink-0" />}
                        <button
                          onClick={(e) => {
                            e.stopPropagation();
                            onDelete(c.id);
                          }}
                          className="md:opacity-0 group-hover:opacity-100 text-subtext hover:text-danger-text shrink-0"
                          title="Delete conversation"
                        >
                          <Icon name="x" className="!w-4 !h-4" />
                        </button>
                      </>
                    )}
                  </div>
                );
              })}
            </div>
          ))}
        </div>

        <button
          onClick={() => {
            onOpenProfile();
            onClose?.();
          }}
          className={`flex items-center gap-2.5 px-2 pt-2.5 pb-0.5 border-t border-line text-sm text-left text-text ${
            view === "profile" ? "opacity-100" : ""
          }`}
        >
          <span className="w-7 h-7 rounded-full bg-accentbg text-accent grid place-items-center text-xs font-semibold shrink-0">
            {(user?.display_name || "?").slice(0, 1).toUpperCase()}
          </span>
          <span className="min-w-0 flex-1">
            <span className="block truncate">{user?.display_name || "Account"}</span>
          </span>
        </button>
      </aside>
    </>
  );
}
