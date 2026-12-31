# 09: a project's page

## The document

<!-- example: a project -->
```json
{
 "path": "01-Projects/Bakery/Bakery.md",
 "name": "Bakery",
 "title": "Bakery",
 "letter": "B",
 "day": "2026-03-10",
 "counts": {
  "objectives_done": 1,
  "objectives_total": 3,
  "waiting": 2,
  "threads": 1,
  "last_touched": "2026-03-10"
 },
 "why": {
  "text": "People order cakes for pickup. Each lost order costs a day.",
  "more": false
 },
 "state": {
  "text": "The order form is live. Prices come next.",
  "more": true,
  "changed": "2026-03-09"
 },
 "decisions": {
  "items": [
   {
    "id": "a1f8e7c96b127384",
    "date": "2026-03-09",
    "aside": null,
    "decision": "prices in one table.",
    "why": null,
    "beat": null,
    "line": null
   },
   {
    "id": "40d2d8d1f73ee4fd",
    "date": "2026-03-01",
    "aside": null,
    "decision": "one form for all orders, simpler than two.",
    "why": null,
    "beat": null,
    "line": null
   }
  ],
  "total": 2,
  "stamp": "50177644f0b5"
 },
 "waiting": {
  "items": [
   {
    "kind": "blocked",
    "title": "Bakery is blocked",
    "detail": "Waiting for the price list",
    "note": {
     "path": "01-Projects/Bakery/Bakery.md",
     "open": "<vault>/01-Projects/Bakery/Bakery.md"
    },
    "command": null,
    "project": "Bakery"
   },
   {
    "kind": "draft",
    "title": "Planned the holiday menu",
    "detail": null,
    "note": {
     "path": "Daily/2026-03-05.md",
     "open": "<vault>/Daily/2026-03-05.md"
    },
    "command": null,
    "id": "d1",
    "date": "2026-03-05",
    "project": "Bakery",
    "what": "Planned the holiday menu",
    "outcome": "",
    "account": "acme",
    "line": "- [[Bakery]] Planned the holiday menu (auto:session, acme) ^d1"
   }
  ],
  "totals": {
   "question": 0,
   "error": 0,
   "check": 0,
   "access": 0,
   "update": 0,
   "blocked": 1,
   "machine": 0,
   "draft": 1
  },
  "total": 2
 },
 "objectives": {
  "items": [
   {
    "text": "Holiday menu page",
    "before": "- [ ] ",
    "after": "",
    "due": null,
    "done": false,
    "done_on": null,
    "section": null,
    "depth": 0,
    "in_thread": false
   },
   {
    "text": "Photos of the cakes",
    "before": "- [ ] ",
    "after": "",
    "due": null,
    "done": false,
    "done_on": null,
    "section": "Later",
    "depth": 0,
    "in_thread": false
   },
   {
    "text": "Order form",
    "before": "- [x] ",
    "after": " ✅ 2026-03-10",
    "due": null,
    "done": true,
    "done_on": "2026-03-10",
    "section": null,
    "depth": 0,
    "in_thread": false
   }
  ],
  "next": 0,
  "writable": true,
  "sections": [
   null,
   "Later"
  ],
  "done": 1,
  "total": 3
 },
 "threads": [
  {
   "thread": "thread-bakery",
   "title": "Order form",
   "project": {
    "letter": "B",
    "name": "Bakery",
    "path": "01-Projects/Bakery/Bakery.md"
   },
   "machine": "my-laptop",
   "state": "idle",
   "since": "2026-03-10T07:49:00.000Z",
   "waiting_known": true,
   "tokens": 48500,
   "compactions": 0,
   "compacts_at": 167000,
   "share": 0.2904,
   "near": false,
   "groups": null,
   "reserve": 33000,
   "frees": null,
   "turns_left": {
    "turns": 237,
    "mark": "≈"
   },
   "ridge": null,
   "link": "https://app.t3.codes/threads/env-page/thread-bakery",
   "compact": false
  }
 ],
 "activity": {
  "items": [
   {
    "kind": "log",
    "at": "2026-03-10",
    "text": "Fixed the form rejecting long names",
    "outcome": ""
   },
   {
    "kind": "log",
    "at": "2026-03-10",
    "text": "22 commits",
    "outcome": "latest: tidy the form"
   },
   {
    "kind": "log",
    "at": "2026-03-10",
    "text": "Fixed the order form",
    "outcome": "Live, two orders resent"
   },
   {
    "kind": "tick",
    "at": "2026-03-10",
    "text": "Order form",
    "outcome": null
   },
   {
    "kind": "decision",
    "at": "2026-03-09",
    "text": "prices in one table.",
    "outcome": null
   },
   {
    "kind": "decision",
    "at": "2026-03-01",
    "text": "one form for all orders, simpler than two.",
    "outcome": null
   }
  ],
  "total": 6,
  "page": 0,
  "days": [
   0,
   0,
   0,
   0,
   0,
   0,
   0,
   0,
   0,
   0,
   0,
   0,
   0,
   0,
   0,
   0,
   0,
   0,
   1,
   0,
   0,
   0,
   0,
   0,
   0,
   0,
   1,
   4
  ],
  "stamp": "99a9417718a1"
 },
 "links": {
  "nodes": [
   {
    "path": "01-Projects/Garden/Garden.md",
    "title": "Garden",
    "kind": "project",
    "links": 6
   },
   {
    "path": "Daily/2026-03-05.md",
    "title": "2026-03-05",
    "kind": "daily",
    "links": 2
   },
   {
    "path": "Daily/2026-03-10.md",
    "title": "2026-03-10",
    "kind": "daily",
    "links": 2
   },
   {
    "path": "01-Projects/Bakery/Oven.md",
    "title": "Oven",
    "kind": "note",
    "links": 1
   }
  ],
  "edges": [
   [
    "01-Projects/Garden/Garden.md",
    "Daily/2026-03-05.md"
   ],
   [
    "01-Projects/Garden/Garden.md",
    "Daily/2026-03-10.md"
   ]
  ],
  "points": [
   {
    "of": [
     "01-Projects/Garden/Garden.md"
    ]
   },
   {
    "of": [
     "01-Projects/Garden/Garden.md"
    ]
   },
   {
    "of": [
     "01-Projects/Garden/Garden.md"
    ]
   }
  ],
  "total": 4,
  "more": 0
 },
 "grouped": []
}
```
