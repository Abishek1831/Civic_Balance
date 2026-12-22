# Frontend Patch Notes (Member 1 — Existing `frontend/` App)

Apply these 3 small fixes to your existing `frontend/` files and switch to live API mode:

## 1. Switch Frontend to Live Backend (`frontend/.env.local`)
```env
NEXT_PUBLIC_API_MODE=live
NEXT_PUBLIC_API_BASE_URL=http://localhost:8000
```

## 2. Tighten `allowedDevOrigins` (`frontend/next.config.ts`)
Replace:
```ts
allowedDevOrigins: ['*'],
```
With:
```ts
allowedDevOrigins: ['localhost:3000', '127.0.0.1:3000'],
```

## 3. Fix Reduced-Motion Early Return (`frontend/app/page.tsx`)
In the `IntersectionObserver` `useEffect`, replace early `return;` with:
```ts
if (typeof window === 'undefined' || !('IntersectionObserver' in window) || window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
  setWorkflowVisible(true);
  return;
}
```

## 4. Dynamic `<html lang>` for Tamil / English (`frontend/components/AppShell.tsx` or `I18nProvider`)
Sync the document language attribute whenever the active locale changes:
```ts
useEffect(() => {
  document.documentElement.lang = locale === 'ta' ? 'ta' : 'en';
}, [locale]);
```

## 5. Security Note on Auth Tokens
When deploying publicly, move JWT storage from `localStorage` to `HttpOnly; Secure; SameSite=Lax` cookies and enforce server-side checks (already implemented in `backend/app/auth.py`).
