import { Link, Outlet } from "react-router-dom";

export default function App() {
  return (
    <div className="app">
      <div className="header">
        <h1><Link to="/" style={{ color: "inherit" }}>docbot</Link></h1>
        <span className="muted">auto-doc for service repos</span>
      </div>
      <Outlet />
    </div>
  );
}
