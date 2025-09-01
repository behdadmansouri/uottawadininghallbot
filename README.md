# uottawadininghallbot

meals, stations, items

## TODOs
poetry?
ideologically, when is it best to use nested lists vs headers? I guess 1 when it's only a few lines, use lists?
What does vscode have less than jetbrains? find it
What was git staging again?

### json
Some food items are Duplicates. Maybe deduplicating at the json level is a good idea?

### printing
Emoji for vegan/halal/... tags, instead of writing them
Change print order to: Grill, rooted, world, trattoria, a la minute

### pro
Option to have no \n and only put the emojis for station name

### alert
tomorrow's? Out of the ordinary alert?
All dates so you make blacklist

### refactor
seperate the fetcher better

### test
Test the formatter seperately (test for no right arrow keys and no wrong vegetarians)
Test sends, send to a dummy telegram channel
read, comment everything based on what it does, make a list of functionalities, then test.


## Questions
The way blacklist is done... It looks to be a pythonic way that I don't know. What can I learn from it?

## What I learned
My previous code was a tangled mess. I just had to remember my requirements (wish I wrote some tests!) and give the html (thankfully just the relevant portion was enough) to an LLM, ask it to scrape it.

I'm glad I wrote some tests here, but they could be more modular. The whole code could be more modular, like a fetcher with its own test, a formatter with its own test and a bs4 with its own test.