---
date: 2026-03-01 09:00:00
layout: post
title: The First Chatbot and Its Reluctant Creator
subtitle: Joseph Weizenbaum built ELIZA to see how a computer might carry on a conversation. A psychiatrist at Stanford saw a way to make therapy available to hundreds of people an hour.
description: Joseph Weizenbaum built ELIZA to see how a computer might carry on a conversation. A psychiatrist at Stanford saw a way to make therapy available to hundreds of people an hour.
image: /assets/img/uploads/the-first-chatbot-and-its-reluctant-creator.jpg
optimized_image: /assets/img/uploads/the-first-chatbot-and-its-reluctant-creator.jpg
category: tech
tags:
  - "Licence Raj"
  - "Technology"
  - "Global"
author: sidart
paginate: false
main_era: "Licence Raj (1947-1991)"
eras_covered:
  - "War & Freedom (1919-1947)"
  - "Licence Raj (1947-1991)"
  - "Current (2010-)"
business_types:
  - "Telecom & IT"
  - "Engineering & Machinery"
regions:
  - "Global: Americas"
sources:
  - title: "The Age of Genius"
    publisher: "TheGreySwan"
    url: "https://thegreyswan.substack.com/p/the-age-of-genius"
---
---

Joseph Weizenbaum's secretary had watched him work on ELIZA for months. One day, she sat down at the terminal and began typing. After a few exchanges, she asked him to leave the room. Weizenbaum told the story in his 1976 book, *Computer Power and Human Reason*. In the same passage, he recalled proposing that he might arrange to read the conversations people had with the machine overnight. People accused him of spying. The computer scientist who had written the programme had discovered that its users already had a view about who was entitled to read what they told it.

A decade earlier, in January 1966, Weizenbaum had introduced ELIZA in *Communications of the ACM*. It ran on an IBM 7094 at MIT. Time-sharing let several people use the same mainframe through separate terminals. You typed on a remote typewriter, hit the carriage return twice and waited for the machine to type back. One peculiarity of the system was that you couldn't type a question mark. MIT's software treated it as a command to delete the line.

ELIZA took its name from Eliza Doolittle in George Bernard Shaw's *Pygmalion*. Its way of speaking could be changed by giving it a different script. DOCTOR, the one that made it famous, borrowed the manner of a psychotherapist in the tradition of Carl Rogers, drawing people out by reflecting their words back to them. Weizenbaum explained the choice with an example. If you told a therapist you had been on a long boat ride and the therapist asked you to tell them about boats, you might assume they wanted to hear what the trip had meant to you. The question worked with very little knowledge of boats.

In the transcript Weizenbaum published, a woman typed, "My mother takes care of me." The machine replied, "WHO ELSE IN YOUR FAMILY TAKES CARE OF YOU". ELIZA picked out a keyword, broke the sentence into pieces and fitted some of the words into a new line. It could also bring up a detail from earlier in the session. When the woman ran out of things to say about her father, the programme returned to something she had said about her boyfriend at the start. The chess-playing Turk in TheBizdom's [Story of Automation](https://www.thebizdom.in/story-of-automation/) relied on a player hidden in its cabinet. The person who supplied ELIZA with its stock of family troubles was sitting in front of it.

## Several hundred patients an hour

At Stanford, psychiatrist Kenneth Colby and his colleagues James Watt and John Gilbert were building a programme of their own. Their February 1966 paper described a system that could recognise about 500 words or phrases and had 450 ways of replying. It kept track of topics so it could steer a conversation back to them. The researchers proposed that a human therapist might monitor sessions and step in when needed. If the approach proved beneficial, they reckoned a time-sharing computer might handle several hundred patients an hour. In a hospital short of therapists, the appeal of that arithmetic was easy to see.

Colby later built PARRY, a programme written to simulate a patient with paranoid beliefs. In September 1972, researchers put PARRY at Stanford in conversation with a version of DOCTOR running at Bolt Beranek and Newman. PARRY kept returning to crooked gambling at the racetrack. DOCTOR kept asking what it meant to him. The transcript, preserved as RFC 439 by a young Vint Cerf, ends with PARRY saying goodbye and DOCTOR presenting a bill for $399.29.

By 1976, Weizenbaum was willing to grant that programmers might one day build a much more convincing therapist. He still objected to giving a machine the job. A clinician had to exercise judgment about what a person needed and take responsibility for the choice. He considered that part of the work itself. John McCarthy, who had coined the term *artificial intelligence*, read the early chat experiments differently. People asked to judge a conversation from a few lines of text could be fooled, he argued, and a little instruction about what to look for might help them do better.

## Getting the original to speak again

For decades, most people who met ELIZA were using a rewrite. Bernie Cosell's Lisp version travelled over the ARPANET. In 1977, *Creative Computing* printed a BASIC version by Jeff Shrager that readers could type into their own computers. Shrager was also the person who, working with MIT archivist Myles Crowley in 2021, found an early copy of Weizenbaum's original source on a fanfold printout. The restoration team got it running again in December 2024.

The recovered code included a feature that made sense of the name Weizenbaum had borrowed from Shaw. Typing a plus sign took ELIZA out of conversation mode and let the user change the rules it answered by. When you typed it, the machine replied, "PLEASE INSTRUCT ME".

*Adapted and expanded from [The Age of Genius](https://thegreyswan.substack.com/p/the-age-of-genius), originally published in TheGreySwan.*

## Further reading

- [The Stuffed Moose, the Teashop and the First Business Computers](https://www.thebizdom.in/the-stuffed-moose-the-teashop-and-the-first-business-computers/)
- [Attention Is All You Need](https://www.thebizdom.in/attention-is-all-you-need/)
- [Syrma SGS: The Tandons and India's Floppy Disk Business](https://www.thebizdom.in/syrma-sgs-the-tandons-and-indias-floppy-disk-business/)
