import { useEffect, useSyncExternalStore } from "react";
import { Caller } from "./call/Caller";
import { Desk } from "./desk/Desk";

const DEMO =
  "Demo only. India Bharat Bank is a made-up bank, not connected to Bharat Bank or any other real bank. Please don't give real personal details.";

function onHashChange(changed: () => void) {
  window.addEventListener("hashchange", changed);
  return () => {
    window.removeEventListener("hashchange", changed);
  };
}

export function App() {
  const hash = useSyncExternalStore(onHashChange, () => window.location.hash);
  const forTheTeam = hash.startsWith("#/desk");

  useEffect(() => {
    document.title = `${forTheTeam ? "The team's calls" : "Talk to Lakshmi"} | India Bharat Bank`;
  }, [forTheTeam]);

  return (
    <>
      <header>
        <p className="demo">{DEMO}</p>
        <p className="bank">India Bharat Bank</p>
      </header>
      <main>{forTheTeam ? <Desk hash={hash} /> : <Caller />}</main>
    </>
  );
}
