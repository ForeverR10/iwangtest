def confirmed_heroes(slots):
    """Return heroes whose selections are confirmed."""
    return [
        slot["hero_id"]
        for slot in slots
        if slot["selection_confirmation"] == "Confirmed"
    ]


def main():
    slots = [
        {
            "hero_id": "axe",
            "presence_state": "Occupied",
            "selection_confirmation": "Unknown",
        },
        {
            "hero_id": "lion",
            "presence_state": "Occupied",
            "selection_confirmation": "Confirmed",
        },
    ]

    print(confirmed_heroes(slots))


if __name__ == "__main__":
    main()
