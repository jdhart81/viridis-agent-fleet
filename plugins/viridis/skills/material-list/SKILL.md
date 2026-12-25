---
name: material-list
description: Turn building dimensions into a material list to buy, with waste and rounding shown. Use when someone asks how much concrete, framing, drywall, roofing, block, brick, paint, tile, flooring or trim a job needs.
---

# Dimensions to a material list

1. List each part of the job with its dimensions and units. Ask for any that are missing.
2. Call `list_assemblies` on the material-takeoff server to match each part to an assembly type and see the dimensions it needs.
3. Call `calculate_takeoff` with every item in one call.
4. Show a table: item, net quantity, waste allowance, amount to buy. Keep the units the person used where the answer allows it.
5. Say which parts of the job are not covered, and that quantities should be checked against the drawings before ordering. The tool does not price materials.
