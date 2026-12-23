---
date: 2025-11-21 09:00:00
layout: post
title: "Attention Is All You Need"
subtitle: "How artificial general intelligence got its name, and how a translation experiment gave researchers a new way to pursue it."
description: "How artificial general intelligence got its name, and how a translation experiment gave researchers a new way to pursue it."
image: /assets/img/uploads/attention-is-all-you-need.jpg
optimized_image: /assets/img/uploads/attention-is-all-you-need.jpg
category: tech
tags:
  - "Current era"
  - "Technology"
  - "Global"
author: sidart
paginate: false
main_era: "Current (2010-)"
eras_covered:
  - "War & Freedom (1919-1947)"
  - "Licence Raj (1947-1991)"
  - "Current (2010-)"
business_types:
  - "Telecom & IT"
regions:
  - "Global: Americas"
---
---

In 1997, a University of Maryland graduate student named Mark Gubrud wrote a paper for a conference on molecular nanotechnology. He was trying to work out what might happen to international security if machines could take over much of the intellectual work involved in running factories and military operations. His paper contains one of the earliest documented uses of the phrase *artificial general intelligence*. Gubrud meant a machine that could acquire knowledge, reason with it and put it to work across jobs that ordinarily required a person. Its software, he observed, could be copied far faster than a person could be educated.

That same year, IBM's Deep Blue beat Garry Kasparov in a six-game match. Its hardware could examine 200 million chess positions a second. Claude Shannon had published a paper on computer chess in 1950, hoping that a solution would help researchers tackle other problems that required judgement. A machine that met Gubrud's definition would have had to draw on knowledge well outside chess.

## Giving the idea a name

Shannon was one of four men who signed the 1955 proposal for a summer research project at Dartmouth College. John McCarthy, Marvin Minsky, IBM's Nathaniel Rochester and Shannon, then at Bell Labs, proposed bringing ten researchers together for two months. They wanted to see whether computers could use language, form concepts and improve themselves. Their working assumption was that any aspect of intelligence could, in principle, be described precisely enough for a machine to simulate it.

Alan Turing had already considered an older objection in his 1950 paper on the imitation game. Ada Lovelace had argued that Charles Babbage's Analytical Engine could only do what people knew how to order it to do. Turing recalled how often machines surprised him, sometimes because he had made a hurried assumption about the voltage in an experiment. By 1959, Allen Newell, J. C. Shaw and Herbert Simon were testing a General Problem Solver that reused a strategy across symbolic logic and trigonometry. It compared the current state of a problem with the desired result and looked for a move that would narrow the gap. Its programmers still had to supply the permissible moves for each subject.

The phrase had a second beginning. Ben Goertzel recalled that in 2002 he and Cassio Pennachin were looking for a title for a collection on machines with broad, human-level abilities. Shane Legg suggested *Artificial General Intelligence*. Goertzel learnt of Gubrud's earlier use years later. Springer published the book in 2007. The following March, the first conference under that name brought researchers to the University of Memphis.

## Eight GPUs and a translation test

In June 2017, Ashish Vaswani and seven co-authors posted "Attention Is All You Need". Their task was machine translation. Three years earlier, Dzmitry Bahdanau, Kyunghyun Cho and Yoshua Bengio had shown how a translation system could learn to give more weight to the relevant parts of a source sentence as it produced each word. The 2017 team built its Transformer around attention, using it to let words within the same sentence draw information directly from one another.

Earlier systems typically processed a sentence in sequence, carrying information from one position to the next. The Transformer could process many positions at once during training, giving its graphics processors more work they could do in parallel. The team trained its larger model for three and a half days on eight Nvidia P100 GPUs and reported a record on an English-to-German translation benchmark. The paper's final section proposed trying the architecture on images, audio and video.

OpenAI used a Transformer in 2018 to learn from large amounts of text by predicting what came next. It could then adapt the same pretrained model to several language tasks. By 2020, GPT-3 could pick up some tasks from a few examples typed into the prompt, without another round of training. The same 175-billion-parameter model could translate and unscramble words. It struggled, though, on tests of whether one statement logically followed from another.

OpenAI's 2018 charter defined AGI in terms of systems that could work largely on their own and outperform people at most economically valuable work. In 2023, Legg and his colleagues at Google DeepMind proposed scoring the range of tasks a system could handle separately from how well it performed them. In their scheme, a competent AGI would have to match at least the median skilled adult across most cognitive tasks. They placed ChatGPT and Bard in the emerging category at the time. Even an English writing test came with a condition. The human comparison group would consist of adults who were already literate and fluent in English. A benchmark for general intelligence would have to make that choice again for every skill it included.

## Further reading

- [Syrma SGS: The Tandons and India's Floppy Disk Business](https://www.thebizdom.in/syrma-sgs-the-tandons-and-indias-floppy-disk-business/)
- [The Moth in Relay 70: Why Computing Borrowed Edison's Word for a Fault](https://www.thebizdom.in/the-moth-in-relay-70-why-computing-borrowed-edisons-word-for-a-fault/)
- [Bit and Byte](https://www.thebizdom.in/bit-and-byte/)
