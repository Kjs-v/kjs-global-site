// KJS Chat: the emojis we offer (our own list, no package: decided 14 Dec 2026). Reactions must be emojis: the
// server checks too (backend/app/services/chat_reactions.py clean_emoji). No keycaps (1️⃣): they contain digits,
// which the server refuses on purpose.
export const QUICK_REACTIONS = ['👍', '❤️', '😂', '😮', '😢', '🙏'];

export type EmojiGroup = { key: string; label: string; icon: string; emojis: string[] };

const list = (s: string) => s.split(' ').filter(Boolean);

export const EMOJI_GROUPS: EmojiGroup[] = [
  {
    key: 'smileys', label: 'Smileys', icon: '😀',
    emojis: list('😀 😃 😄 😁 😆 😅 🤣 😂 🙂 🙃 😉 😊 😇 🥰 😍 🤩 😘 😗 😚 😋 😛 😜 🤪 😝 🤗 🤭 🤫 🤔 🤐 🤨 😐 😑 😶 😏 😒 🙄 😬 😌 😔 😪 😴 😷 🤒 🤕 🤢 🥵 🥶 😵 🤯 🤠 🥳 😎 🤓 🧐 😕 😟 🙁 😮 😯 😲 😳 🥺 😦 😧 😨 😰 😥 😢 😭 😱 😖 😣 😞 😓 😩 😫 🥱 😤 😡 😠 🤬'),
  },
  {
    key: 'hands', label: 'Hands and people', icon: '👍',
    emojis: list('👍 👎 👌 ✌️ 🤞 🤟 🤘 🤙 👈 👉 👆 👇 ☝️ ✋ 🤚 🖐️ 🖖 👋 🤝 🙏 👏 🙌 👐 🤲 💪 ✍️ 🫡 🙋 🙆 🙅 🤷 🤦 💁 🙇 🧑‍💻 🧑‍💼 👨‍👩‍👧'),
  },
  {
    key: 'hearts', label: 'Hearts and symbols', icon: '❤️',
    emojis: list('❤️ 🧡 💛 💚 💙 💜 🖤 🤍 🤎 💔 💕 💞 💓 💗 💖 💘 💝 ✨ ⭐ 🌟 💫 🔥 💯 ✅ ☑️ ✔️ ❌ ❎ ⚠️ ❗ ❓ 💡 📌 📍 🎯 🚩 🔔 🎉 🎊 🏆 🥇'),
  },
  {
    key: 'work', label: 'Work and things', icon: '💼',
    emojis: list('💼 📁 📂 📄 📃 📑 📊 📈 📉 🗂️ 📅 📆 🗓️ ⏰ ⏳ ⌛ 📞 ☎️ 📱 💻 🖥️ ⌨️ 🖨️ 📧 ✉️ 📨 📦 🏷️ 🧾 💰 💵 💳 🧮 🔑 🔒 🔓 🛠️ 🔧 🚚 🏭 🏢'),
  },
  {
    key: 'food', label: 'Food and drink', icon: '☕',
    emojis: list('☕ 🍵 🧋 🥤 🍺 🍻 🥂 🍰 🎂 🧁 🍫 🍬 🍪 🍕 🍔 🍟 🌮 🍜 🍛 🍚 🍱 🥗 🍎 🍌 🍉 🍇 🥭 🍓'),
  },
  {
    key: 'nature', label: 'Nature and travel', icon: '🌿',
    emojis: list('🌞 🌤️ ⛅ 🌧️ ⛈️ 🌈 ❄️ 🌊 🌿 🌱 🌸 🌻 🌹 🍀 🐶 🐱 🐘 🦁 🐯 🦋 🐝 ✈️ 🚗 🚕 🚌 🚆 🏠 🏝️ 🗺️ 🌍'),
  },
];
