"""QuickTime timed metadata reference constants. Only the two hex strings are adapted.
Sources: https://github.com/BuddhaNag12/glitter-live/blob/main/LiveWall/Core/LivePhoto/LivePhotoMetadata.swift
and its credited upstream https://github.com/Yuyang16Z/LivePaper
These are a compatibility profile, not measurements of the input device or a published Apple spec.

MIT License

Copyright (c) 2026 Buddha Nag
Copyright (c) 2026 Yuyang Zeng

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""

SETUP = bytes.fromhex("""
62706c6973743030d301020304050c5f10214c69766550686f746f4d657461646174615365747570
4461746156657273696f6e5d53797374656d56657273696f6e5f10114672616d65776f726b566572
73696f6e731001d3060708090a0b5f101350726f647563744275696c6456657273696f6e5b50726f
647563744e616d655e50726f6475637456657273696f6e583231413532373768596950686f6e6520
4f535431372e30d40d0e0f10111213145a436f72654d6f74696f6e5d434d43617074757265436f72
655e483130495350536572766963657359436f72654d6564696158323836382e302e32573434362e
352e335432302e325e333034352e36392e322e31312e340008000f0033004100550057005e007400
80008f009800a200a700b000bb00c900d800e200eb00f300f8000000000000020100000000000000
1500000000000000000000000000000107
""")
RECORD = bytes.fromhex("""
03000000bdc36d3ce3b5eb6d800000007b80ad425a2d64410a08cb3e7feea6bd79e9f63f00008040
0400ff00000000000000000000000000000000000000000007000000525e873ee66e52bf1b2a6ac4
d37862bf761ed23dde3f8ec313f52f39b2f04439ff309dbf1a17f1ed1b070000206796ed1b070000
00000000000000000000000000000000
""")
