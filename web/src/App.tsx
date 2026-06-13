import { Link, Outlet } from "react-router-dom";

export default function App() {
  return (
    <div className="app">
      <div className="header" style={{ display: "flex", alignItems: "center", gap: 12 }}>
        <h1 style={{ margin: 0 }}>
          <Link to="/" style={{ color: "inherit" }}>Onboarder</Link>
        </h1>
        <span className="muted">auto-doc for service repos</span>
        <span style={{ marginLeft: "auto" }}>
          <Link to="/">
            <button>Home</button>
          </Link>
        </span>
      </div>
      <Outlet />
    </div>
  );
}
