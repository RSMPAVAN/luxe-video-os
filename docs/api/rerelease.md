# Release calendar and re-releases

Every film goes out again 10 days after it was posted, without end and without a daily limit. News never does. Refusals are status 400 with `{"detail": "one plain sentence"}`. Show the sentence as it is. Times (`since`, `at`, `posted_at`) are Unix seconds, dates are `YYYY-MM-DD`, some with ` HH:MM`. File paths open under `/files/<path>`. In the examples long lists are cut to two entries, and `"..."` stands for more.

## GET /api/releases?start=2026-12-25&end=2027-01-16
At most one year. Without dates: the next 30 days.
```json
{
 "what": "First releases, and every film again after 10 days. News is never released again.",
 "from": "2026-12-25",
 "to": "2027-01-16",
 "every_days": 10,
 "needs_you": 0,
 "days": [
  {
   "date": "2026-12-25",
   "items": [
    {
     "id": null,
     "film_id": 1,
     "title": "Shampoo sachet",
     "show": "grey",
     "show_name": "Explainers",
     "type": "first",
     "number": 0,
     "day": "2026-12-25",
     "time": "",
     "state": "posted",
     "posted_at": 1798199984.855283,
     "late": false,
     "sentence": "Posted.",
     "link": "#/film/1"
    }
   ]
  },
  {
   "date": "2026-12-30",
   "items": [
    {
     "id": null,
     "film_id": 2,
     "title": "Rain in Hyderabad",
     "show": "grey",
     "show_name": "Explainers",
     "type": "first",
     "number": 0,
     "day": "2026-12-30",
     "time": "",
     "state": "making",
     "posted_at": null,
     "late": false,
     "sentence": "The script waits for your yes.",
     "link": "#/film/2"
    }
   ]
  }
 ]
}
```

- `type`: `first` or `again`. `number`: 0 for the first release, then 1, 2, 3. `id` is only there for a re-release that has a date.
- `late`: its date is over and it was not posted.
- `needs_you`: how many in this range are ready to post or stopped.

## GET /api/releases/<id>
```json
{
 "id": 1,
 "film_id": 1,
 "title": "Shampoo sachet",
 "show": "grey",
 "show_name": "Explainers",
 "type": "again",
 "number": 1,
 "day": "2027-01-04",
 "state": "planned",
 "late": false,
 "hook": null,
 "file": null,
 "taken_out": [],
 "posted_at": null,
 "goes_out_as": "YouTube Short, Reel",
 "sentence": "Planned. It is prepared the day before.",
 "link": "#/pack/1",
 "steps": [
  {
   "name": "Date set",
   "state": "done"
  },
  {
   "name": "New hook, cover and texts",
   "state": "next"
  }
 ],
 "next": "It is prepared the day before 2027-01-04.",
 "pack": null
}
```

`next` is a sentence. `file` is the 9:16 film with its new opening. `pack` is the whole post pack (see postpack.md) once it is made. `taken_out` lists lines of a movie review that were cut because they are no longer true.

## POST /api/releases/<id>
`{"action": "posted"}` after he posted it by hand: the next date is set 10 days later. `{"action": "again"}` checks a stopped one again. `{"action": "stop"}` ends the re-releases of this film; `again` brings them back. The answer has the same shape as GET.

## States
| State | Sentence |
| --- | --- |
| `making` | Only first releases: the crew is working on it, or it waits for a yes. |
| `planned` | Planned. It is prepared the day before. |
| `ready` | Ready. Post it by hand, then press Posted. |
| `stopped` | Stopped, with the reason: no brand consent, permission ended, old movie lines. |
| `posted` | Posted. Only after his click. |
| `later` | Expected. The date is set when the one before is posted. Show it lighter. |

## What the owner decides
When he posts it, and what to do with a stopped one.
