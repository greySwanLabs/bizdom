---
date: 2018-10-14 11:00:00 +0530
layout: post
title: How Gulliver's Boiled Eggs Named Computer Byte Order
subtitle: The 1726 satirical novel behind computing's "big-endian" and "little-endian" divide.
description: The 1726 satirical novel behind computing's "big-endian" and "little-endian" divide.
image: /assets/img/uploads/how-gullivers-boiled-eggs-named-computer-byte-order.jpg
optimized_image: /assets/img/uploads/how-gullivers-boiled-eggs-named-computer-byte-order.jpg
category: tech
tags:
- Licence Raj
- Technology
- Culture & History
- Education
- Global
author: sidart
paginate: false
main_era: Licence Raj (1947-1991)
eras_covered:
- Before 1757
- Licence Raj (1947-1991)
business_types:
- Telecom & IT
- Media & Publishing
regions:
- 'Global: UK & Europe'
cover_alt: How Gulliver's Boiled Eggs Named Computer Byte Order editorial cover illustration for TheBizdom
questions:
- What is the story behind How Gulliver's Boiled Eggs Named Computer Byte Order?
- What were the key turning points for How Gulliver's Boiled Eggs Named Computer Byte Order?
- What drove the rise of How Gulliver's Boiled Eggs Named Computer Byte Order?
read_next:
- the-immigration-law-that-made-indian-america
- the-satellite-that-visited-2400-indian-villages
- how-ahmedabad-won-the-iim-meant-for-bombay
---

Endianness is a technical term used in computing to describe the order of bytes in a multibyte value. It can be either big-endian or little-endian, placing the most significant byte first or the least significant byte first. Surprisingly, the terminology is derived from Jonathan Swift's 1726 satirical novel *Gulliver's Travels*. In the book, a bitter civil conflict and war between the tiny empires of Lilliput and Blefuscu erupts over which end of a boiled egg should be cracked first.

Swift wrote the feud between the "Big-Endians" and "Little-Endians" to lampoon the bloody religious schisms between Catholics and Protestants in England and France. More than two and a half centuries later, on 1 April 1980, computer scientist Danny Cohen borrowed Swift's absurdity for a classic technical note titled *On Holy Wars and a Plea for Peace*. Hardware architects and networking engineers were locked in fierce arguments over byte order, with neither side able to prove decisive superiority.

Consider the hexadecimal number 1234, represented by two bytes, 12 and 34. A big-endian machine can store them in the order 12, 34; a little-endian machine can store them as 34, 12. Either arrangement works if the program knows which convention to expect. Difficulties arise when a computer reading data from another system assumes a different arrangement. Cohen's paper argued for a shared convention for communication rather than expecting the computer manufacturers to redesign all their processors. A literary joke described the distinction more memorably than the underlying technical terminology.

Cohen noted one distinction from Swift's story: computers needed a convention when exchanging data. Both approaches nevertheless survived. Intel and AMD x86 processors use little-endian byte order, whereas the Internet's TCP/IP protocols standardised many of their multibyte fields on big-endian order, still called network byte order.
