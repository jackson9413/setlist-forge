"""Built-in sample briefs.

Four briefs that show the tool working on different shapes of gig: a
tight support slot, a wedding band with two long sets, an open mic night
where half the data is missing, and a well-prepared function band.
"""

from __future__ import annotations

from typing import Dict, List

SAMPLES: Dict[str, Dict[str, str]] = {
    "pub_support_slot": {
        "label": "Support slot - 45 minutes, one set, tight",
        "brief": """[Set]
Name: Friday support slot - The Rusty Nail
Venue: The Rusty Nail
Date: 2026-12-04
Slot: 45
Sets: 1
Talk: 15
Encore: yes
Style: soul / classic rock
Band: The Nightjar Trio

[Songs]
Wild Horses | Rolling Stones | G | 138 | 3:22 | 5 | opener
Sixteen Tons | Tennessee Ernie Ford | E | 126 | 2:38 | 4 | cover
I Wanna Be Your Man | Rolling Stones | G | 112 | 1:52 | 3 | cover
Proud Mary | CCR | D | 116 | 3:32 | 4 | cover, capo 2
Brown Eyed Girl | Van Morrison | G | 103 | 3:28 | 4 | cover
Dreams | Fleetwood Mac | F | 120 | 4:18 | 3 | cover, capo 3
Route 66 | Bobby Fuller | E | 167 | 2:40 | 5 | cover
Tush | ZZ Top | A | 125 | 3:30 | 4 | cover, capo 2
Gimme Shelter | Rolling Stones | A | 128 | 5:52 | 5 | closer, needs practice
Second Nature | Screamin' Jay Hawkins | E | 130 | 2:56 | 3 | cover, filler
Bring It On Home | B.B. King | G | 116 | 2:14 | 3 | cover, filler
Spirit in the Sky | Norman Greenbaum | A | 129 | 3:32 | 4 | encore
""",
    },
    "wedding_two_sets": {
        "label": "Wedding band - two long sets, lots of covers",
        "brief": """[Set]
Name: Wedding - Hartley / Okonkwo
Venue: Ashcombe Barn
Date: 2026-12-12
Slot: 55
Sets: 2
Talk: 20
Encore: yes
Style: modern soul / Motown
Band: The Ashcombe Six

[Songs]
Lovely Day | Bill Withers | E | 100 | 3:48 | 4 | cover
Valerie | Amy Winehouse | F | 105 | 3:26 | 5 | cover
Signed Sealed Delivered | Stevie Wonder | F | 108 | 2:40 | 4 | cover
Superstition | Stevie Wonder | Eb | 100 | 4:22 | 4 | cover, capo 3
Dancing in the Moonlight | Toploader | F | 119 | 3:40 | 5 | cover
Thinking Out Loud | Ed Sheeran | G | 80 | 4:56 | 2 | cover, acoustic
Ain't No Mountain High Enough | Marvin Gaye | F | 108 | 2:58 | 4 | cover, filler
Endless Love | Diana Ross | G | 74 | 4:08 | 2 | cover, acoustic
You Are the Best Thing | Etta James | G | 96 | 3:16 | 4 | cover
At Last | Etta James | F | 66 | 3:00 | 3 | cover
I Can't Stop Loving You | Rufus | E | 96 | 3:24 | 4 | cover
Let's Stay Together | Al Green | G | 116 | 3:52 | 5 | cover
Uptown Funk | Bruno Mars | D | 115 | 4:30 | 5 | cover
Just Dance | Lady Gaga | F | 119 | 3:52 | 5 | cover
Marvin Gaye (Tribute) | Motown medley | D | 110 | 4:10 | 4 | medley, needs work
"""
    },
    "open_mic_night": {
        "label": "Open mic night - half the data missing",
        "brief": """[Set]
Name: Thursday open mic
Venue: The Old Library
Style: folk / acoustic

[Songs]
The Water | Crowded House | G | 110 | 3:52 | 3 | acoustic
Hallelujah | Leonard Cohen | C | 84 | 4:26 | 2
Fast Car | Tracy Chapman | D | 102 | 4:50 | 3 | acoustic
Vincent | Don McLean | G | 84 | 4:10 | 2 | acoustic
"""
    },
    "function_band_ready": {
        "label": "Function band - prepared, two sets, no warnings expected",
        "brief": """[Set]
Name: Autumn Wedding - 6pm band
Venue: The Old Rectory
Date: 2026-12-20
Slot: 60
Sets: 2
Talk: 20
Encore: yes
Style: jazz / soul
Band: The Blue Room Trio

[Songs]
Fly Me to the Moon | Frank Sinatra | Am | 140 | 2:52 | 4 | cover
Take the A Train | Duke Ellington | C | 160 | 3:02 | 5 | cover
Autumn Leaves | Nina Simone | Gm | 96 | 3:14 | 3 | cover
Feeling Good | Nina Simone | E | 96 | 3:22 | 4 | cover
My Funny Valentine | Chet Baker | Cm | 68 | 3:48 | 2 | cover, acoustic
Bye Bye Blackbird | Ella Fitzgerald | F | 200 | 3:06 | 5 | cover
Cheek to Cheek | Ella Fitzgerald | G | 200 | 3:38 | 4 | cover
The Very Thought of You | Chet Baker | F | 78 | 4:02 | 2 | cover, acoustic
Satin Doll | Duke Ellington | Eb | 140 | 3:12 | 4 | cover
Blue Bossa | Kenny Dorham | Cm | 140 | 4:44 | 3 | cover
Mack the Knife | Bobby Darin | Fm | 132 | 3:44 | 4 | cover
Mood Indigo | Duke Ellington | Bb | 96 | 3:34 | 3 | cover
Summertime | Billie Holiday | Em | 84 | 3:44 | 2 | cover, acoustic
A Night in Tunisia | Art Blakey | Bb | 180 | 5:32 | 5 | cover
"""
    },
}


def sample_list() -> List[Dict[str, str]]:
    """List the built-in samples for the UI."""
    return [
        {"id": key, "label": value["label"], "brief": value["brief"]}
        for key, value in SAMPLES.items()
    ]
