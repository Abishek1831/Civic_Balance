"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useSyncExternalStore,
  type ReactNode,
} from "react";

export type AppLanguage = "en" | "ta";

interface PreferencesState {
  lang: AppLanguage;
  simpleMode: boolean;
  communityHallMode: boolean;
}

const PREFS_KEY = "civic_balance_prefs";
const PREFS_EVENT = "civic_balance_prefs_change";
const DEFAULT_PREFS: PreferencesState = {
  lang: "en",
  simpleMode: false,
  communityHallMode: false,
};

let cachedRaw: string | null | undefined;
let cachedPrefs: PreferencesState = DEFAULT_PREFS;

function getPrefsSnapshot(): PreferencesState {
  if (typeof window === "undefined") return DEFAULT_PREFS;
  const raw = window.localStorage.getItem(PREFS_KEY);
  if (raw === cachedRaw) return cachedPrefs;
  cachedRaw = raw;
  if (!raw) {
    cachedPrefs = DEFAULT_PREFS;
    return DEFAULT_PREFS;
  }
  try {
    const parsed = JSON.parse(raw) as Partial<PreferencesState>;
    cachedPrefs = {
      lang: parsed.lang === "ta" ? "ta" : "en",
      simpleMode: Boolean(parsed.simpleMode),
      communityHallMode: Boolean(parsed.communityHallMode),
    };
  } catch {
    cachedPrefs = DEFAULT_PREFS;
  }
  return cachedPrefs;
}

function getServerPrefs(): PreferencesState {
  return DEFAULT_PREFS;
}

function subscribePrefs(cb: () => void): () => void {
  if (typeof window === "undefined") return () => {};
  const handler = () => cb();
  window.addEventListener("storage", handler);
  window.addEventListener(PREFS_EVENT, handler);
  return () => {
    window.removeEventListener("storage", handler);
    window.removeEventListener(PREFS_EVENT, handler);
  };
}

const DICTIONARY = {
  en: {
    residentHomeTitle: "Resident Ward Home",
    residentHomeSubtitle:
      "Select your ward to inspect baseline issues and launch the Community Builder.",
    openBuilder: "Open Community Builder",
    viewLeaderboard: "View Ward Leaderboard",
    signOut: "Sign out",
    facilities: "Facilities",
    searchFacilities: "Search facilities...",
    simplePrompt:
      "Where does water stand when it rains? Tap a blue flood tile to place a Storm Drain.",
    simpleMode: "Simple Mode",
    hallMode: "Hall Mode",
    saveDraft: "Save Draft",
    submitPlan: "Submit Plan",
    runStormTest: "Run Storm Test",
    placeOnTile: "Place on Tile",
  },
  ta: {
    residentHomeTitle: "குடியிருப்பாளர் வார்டு முகப்பு",
    residentHomeSubtitle:
      "உங்கள் வார்டைத் தேர்ந்தெடுத்து சமூகத் திட்டமிடலைத் தொடங்குங்கள்.",
    openBuilder: "சமூகத் திட்டமிடலைத் திற",
    viewLeaderboard: "வார்டு தரவரிசைப் பட்டியல்",
    signOut: "வெளியேறு",
    facilities: "வசதிகள்",
    searchFacilities: "வசதிகளைத் தேடு...",
    simplePrompt:
      "மழை பெய்யும்போது எங்கே தண்ணீர் தேங்குகிறது? நீல நிற வெள்ளப் பகுதியில் மழைநீர் வடிகால் வைக்கவும்.",
    simpleMode: "எளிய முறை",
    hallMode: "சமூகக் கூட முறை",
    saveDraft: "வரைவைச் சேமி",
    submitPlan: "திட்டத்தைச் சமர்ப்பி",
    runStormTest: "புயல் சோதனை நடத்து",
    placeOnTile: "கட்டத்தில் வை",
  },
} as const;

export type TranslationKey = keyof (typeof DICTIONARY)["en"];

interface I18nContextValue extends PreferencesState {
  setLang: (lang: AppLanguage) => void;
  setSimpleMode: (next: boolean) => void;
  setCommunityHallMode: (next: boolean) => void;
  t: (key: TranslationKey) => string;
}

const I18nContext = createContext<I18nContextValue | null>(null);

export function I18nProvider({ children }: { children: ReactNode }) {
  const prefs = useSyncExternalStore(subscribePrefs, getPrefsSnapshot, getServerPrefs);

  useEffect(() => {
    document.documentElement.lang = prefs.lang === "ta" ? "ta" : "en";
  }, [prefs.lang]);

  const updatePrefs = useCallback((patch: Partial<PreferencesState>) => {
    const current = getPrefsSnapshot();
    const next: PreferencesState = { ...current, ...patch };
    if (typeof window !== "undefined") {
      window.localStorage.setItem(PREFS_KEY, JSON.stringify(next));
      window.dispatchEvent(new Event(PREFS_EVENT));
    }
  }, []);

  const value = useMemo<I18nContextValue>(
    () => ({
      ...prefs,
      setLang: (lang) => updatePrefs({ lang }),
      setSimpleMode: (simpleMode) => updatePrefs({ simpleMode }),
      setCommunityHallMode: (communityHallMode) => updatePrefs({ communityHallMode }),
      t: (key) => DICTIONARY[prefs.lang][key],
    }),
    [prefs, updatePrefs],
  );

  return (
    <I18nContext.Provider value={value}>
      <div data-community-hall={prefs.communityHallMode ? "true" : "false"}>{children}</div>
    </I18nContext.Provider>
  );
}

export function useI18n(): I18nContextValue {
  const ctx = useContext(I18nContext);
  if (!ctx) {
    throw new Error("useI18n must be used inside I18nProvider");
  }
  return ctx;
}
