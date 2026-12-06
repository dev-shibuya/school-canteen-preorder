const isLocalHost = ["127.0.0.1", "localhost", ""].includes(window.location.hostname);

window.APP_CONFIG = {
  // Replace the production URL below with your deployed Render Web Service URL in Phase 12
  API_BASE_URL: isLocalHost
    ? "http://127.0.0.1:5000"
    : "https://school-canteen-preorder.onrender.com",
  CURRENCY_SYMBOL: "₹",
  SAMPLE_CATEGORIES: [
    { id: "sample-cat-1", category_name: "Hot Meals" },
    { id: "sample-cat-2", category_name: "Sandwiches & Wraps" },
    { id: "sample-cat-3", category_name: "Snacks & Sides" },
    { id: "sample-cat-4", category_name: "Beverages" }
  ],
  SAMPLE_SLOTS: [
    { id: "sample-slot-1", slot_name: "Morning Break", start_time: "09:15:00", end_time: "09:45:00", max_capacity: 80 },
    { id: "sample-slot-2", slot_name: "Lunch Batch 1", start_time: "12:15:00", end_time: "12:45:00", max_capacity: 120 }
  ],
  SAMPLE_ITEMS: [
    {
      id: "sample-1",
      category_id: "sample-cat-1",
      categories: { category_name: "Hot Meals" },
      name: "Paneer Tikka Rice Bowl",
      description: "Spiced grilled paneer served over fragrant jeera rice with mint chutney.",
      price: 95,
      is_available: true,
      stock_quantity: 35,
      average_rating: 4.8,
      review_count: 14
    },
    {
      id: "sample-2",
      category_id: "sample-cat-1",
      categories: { category_name: "Hot Meals" },
      name: "Classic Masala Dosa",
      description: "Crisp golden dosa stuffed with spiced potato masala, coconut chutney, and sambar.",
      price: 70,
      is_available: true,
      stock_quantity: 40,
      average_rating: 4.7,
      review_count: 21
    },
    {
      id: "sample-3",
      category_id: "sample-cat-2",
      categories: { category_name: "Sandwiches & Wraps" },
      name: "Herb Grilled Cheese Panini",
      description: "Toasted sourdough panini with cheddar, mozzarella, and roasted bell peppers.",
      price: 65,
      is_available: true,
      stock_quantity: 30,
      average_rating: 4.6,
      review_count: 9
    },
    {
      id: "sample-4",
      category_id: "sample-cat-3",
      categories: { category_name: "Snacks & Sides" },
      name: "Baked Golden Samosa (2 Pcs)",
      description: "Flaky baked pastry filled with spiced potatoes and green peas.",
      price: 35,
      is_available: true,
      stock_quantity: 60,
      average_rating: 4.9,
      review_count: 32
    },
    {
      id: "sample-5",
      category_id: "sample-cat-4",
      categories: { category_name: "Beverages" },
      name: "Iced Belgian Cold Coffee",
      description: "Chilled espresso blended with milk and dark cocoa.",
      price: 55,
      is_available: true,
      stock_quantity: 45,
      average_rating: 4.8,
      review_count: 18
    },
    {
      id: "sample-6",
      category_id: "sample-cat-4",
      categories: { category_name: "Beverages" },
      name: "Fresh Mint Lemonade",
      description: "Sparkling lime cooler infused with garden mint.",
      price: 30,
      is_available: true,
      stock_quantity: 50,
      average_rating: 4.5,
      review_count: 11
    }
  ]
};

window.formatPrice = function (amount) {
  return `${window.APP_CONFIG.CURRENCY_SYMBOL}${Number(amount || 0).toFixed(2)}`;
};

window.escapeHtml = function (str) {
  if (str === null || str === undefined) return "";
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
};
