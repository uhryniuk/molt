"""What a Result gives you: lines, JSON, bytes, iteration, membership and saving.

Covers: Result.lines, Result.json, Result.stdout_bytes, Result.__iter__, Result.__contains__, Result.save
Run:    python -m molt.examples results --run
"""

import molt as m

fruit = m.cat("in.txt")
print(fruit.lines())  # stdout split into lines
print("apple" in fruit)  # substring of stdout
print(len(fruit.stdout_bytes), "bytes")  # exact bytes, for binary output

for line in fruit:  # iterating a Result walks its lines
    print("-", line)

data = m.printf('{"name": "molt", "deps": []}').json()  # parse stdout as JSON
print(data["name"], data["deps"])

m.sort("in.txt").save("sorted.txt")  # write stdout to a file (append=True to add)
print(m.cat("sorted.txt").lines())

# Output:
# ['banana', 'apple', 'cherry', 'apple']
# True
# 26 bytes
# - banana
# - apple
# - cherry
# - apple
# molt []
# ['apple', 'apple', 'banana', 'cherry']
