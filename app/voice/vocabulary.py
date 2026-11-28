"""HomeSewa's own words. The speech model is given them before it listens, because it does not know names like
Baneshwor or Koteshwor. Keep the areas in step with the areas the chatbot serves.
"""
AREA_WORDS = ["Baneshwor", "Thamel", "Kalanki", "Koteshwor", "Chabahil", "Patan", "Lalitpur", "Bhaktapur", "Boudha"]
SERVICE_WORDS = ["plumber", "electrician", "geyser", "pest control", "deep cleaning", "air conditioner",
                 "washing machine", "salon at home", "carpenter", "painter", "gardener"]
PROMPT_TEXT = ("HomeSewa home services in Kathmandu. Services: " + ", ".join(SERVICE_WORDS) +
               ". Areas: " + ", ".join(AREA_WORDS) + ".")
HOTWORDS = ", ".join(AREA_WORDS + SERVICE_WORDS)
