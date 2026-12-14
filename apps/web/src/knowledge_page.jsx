import { useOutletContext } from "react-router-dom";
import { KnowledgeStudio } from "./knowledge_studio.jsx";

export function KnowledgePage() {
  const session = useOutletContext();
  const role = session && session.role ? session.role : "";
  return (
    <KnowledgeStudio
      role={role}
      showPack={role === "admin"}
      csrfToken={session && session.csrf_token ? session.csrf_token : ""}
    />
  );
}
