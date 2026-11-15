import { useState } from "react";
import { login, register } from "../services/api";

/** Guichet d'entrée : connexion ou création de compte (chacun sa bibliothèque). */
export default function AuthScreen({ onUser }) {
  const [mode, setMode] = useState("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(false);
  const creating = mode === "register";

  const submit = async (event) => {
    event.preventDefault();
    setError(null);
    if (creating && password.length < 8) {
      setError("Le mot de passe doit contenir au moins 8 caractères.");
      return;
    }
    setLoading(true);
    try {
      const { user } = await (creating ? register : login)(email, password);
      onUser(user);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <main id="contenu" className="auth">
      <form className="auth__card" onSubmit={submit} noValidate>
        <h1 className="auth__title">{creating ? "Créer un compte" : "Connexion"}</h1>
        <p className="auth__lead">
          {creating
            ? "Votre bibliothèque de BD est personnelle : personne d'autre ne la voit."
            : "Retrouvez vos planches, vos versions et vos exports."}
        </p>

        <div className="field">
          <label htmlFor="auth-email">Email</label>
          <input
            id="auth-email"
            className="input"
            type="email"
            autoComplete="email"
            required
            value={email}
            onChange={(event) => setEmail(event.target.value)}
          />
        </div>
        <div className="field">
          <label htmlFor="auth-password">
            Mot de passe {creating && <small>8 caractères minimum</small>}
          </label>
          <input
            id="auth-password"
            className="input"
            type="password"
            autoComplete={creating ? "new-password" : "current-password"}
            required
            minLength={creating ? 8 : undefined}
            value={password}
            onChange={(event) => setPassword(event.target.value)}
          />
        </div>

        {error && (
          <p className="alert" role="alert">
            {error}
          </p>
        )}

        <button type="submit" className="btn btn--primary" disabled={loading}>
          {loading ? "Un instant…" : creating ? "Créer mon compte" : "Se connecter"}
        </button>
        <button
          type="button"
          className="btn btn--link"
          onClick={() => {
            setMode(creating ? "login" : "register");
            setError(null);
          }}
        >
          {creating ? "J'ai déjà un compte : me connecter" : "Pas encore de compte ? En créer un"}
        </button>
      </form>
    </main>
  );
}
