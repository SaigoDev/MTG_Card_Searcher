import tkinter as tk
from tkinter import ttk, messagebox
from PIL import Image, ImageTk
import requests
from io import BytesIO
import threading


class MTGapp:
    #Main page with both tabs
    def __init__(self, root):
        self.root = root
        self.root.title("MTG APP")
        self.root.geometry("900x900")

        #Notebook
        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill="both", expand=True)

        #Initialize tabs
        self.search_tab = CardSearchTab(self.notebook)
        self.deck_tab = DeckTab(self.notebook)
        self.createdeck_tab = CreateDeckTab(self.notebook)

        #Add tabs to notebook
        self.notebook.add(self.search_tab.frame, text="Search card")
        self.notebook.add(self.deck_tab.frame, text="Import deck")
        self.notebook.add(self.createdeck_tab.frame, text="Create Deck")


class CardSearchTab:
    #Tab to search cards
    def __init__(self, parent):
        self.frame = ttk.Frame(parent)
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": "MITGApp/1.0"})
        self.image_cache = {}
        self.build_ui()

    #UI of this part
    def build_ui(self):
        title = tk.Label(self.frame, text="🔍 Search card", font=("Arial", 14, "bold"))
        title.pack(pady=10)

        #Input text with autocomplete
        self.entry = tk.Entry(self.frame, width=50)
        self.entry.pack(pady=5)
        self.entry.bind("<KeyRelease>", self.on_key_release)

        #Listbox for autocomplete
        self.suggestions = tk.Listbox(self.frame, width=50, height=5)
        self.suggestions.pack()
        self.suggestions.bind("<<ListboxSelect>>", self.use_suggestions)

        #Main buttons
        btn_frame = ttk.Frame(self.frame)
        btn_frame.pack(pady=10)
        ttk.Button(btn_frame, text="Search", command=self.threaded_search).pack(side="left", padx=5)
        ttk.Button(btn_frame, text="Random card", command=self.threaded_random).pack(side="left", padx=5)

        #Result of text and images
        self.result_label = tk.Label(self.frame, text="", wraplength=400, justify="left")
        self.result_label.pack(pady=10)
        self.image_label = tk.Label(self.frame)
        self.image_label.pack()

    #Events
    def on_key_release(self, event):
        text = self.entry.get().strip()
        if not text:
            self.suggestions.delete(0, tk.END)
            return
        threading.Thread(target=self.autocomplete, args=(text,), daemon=True).start()

    def use_suggestions(self, event):
        selection = self.suggestions.curselection()
        if not selection:
            return
        value = self.suggestions.get(selection[0])
        self.entry.delete(0, tk.END)
        self.entry.insert(0, value)
        self.suggestions.delete(0, tk.END)
        self.threaded_search()

    #Functions
    def threaded_search(self):
        threading.Thread(target=self.search_card, daemon=True).start()

    def threaded_random(self):
        threading.Thread(target=self.get_random_card, daemon=True).start()

    def autocomplete(self, text):
        url = f"https://api.scryfall.com/cards/autocomplete?q={text}"
        data = self.safe_get_json(url)
        if not data or data.get("object") == "error":
            return
        self.suggestions.delete(0, tk.END)
        for name in data.get("data", []):
            self.suggestions.insert(tk.END, name)

    def search_card(self):
        name = self.entry.get().strip()
        if not name:
            self.show_message("Please insert the name of the card")
            return
        
        url = f"https://api.scryfall.com/cards/named?fuzzy={name}"
        data = self.safe_get_json(url)
        if not data or data.get("object") == "error":
            self.show_message(f"Couldn't find the card with name: {name}")
            return
        
        self.display_card(data)

    def get_random_card(self):
        url = "https://api.scryfall.com/cards/random"
        data = self.safe_get_json(url)
        if not data or data.get("object") == "error":
            self.show_message("Error trying to get a random card")
            return
        
        self.display_card(data)

    #Show results
    def display_card(self, data):
        text = f"{data['name']} ({data.get('mana_cost', '')})\n{data['type_line']}\n\n{data.get('oracle_text', '')}"
        self.result_label.config(text=text)

        image_url = data.get("image_uris", {}).get("normal")
        if not image_url:
            self.image_label.config(image=None)
            self.image_label.image = None
            return
        
        img_tk = self.get_cached_image(image_url)
        self.image_label.config(image=img_tk)
        self.image_label.image = ImageTk

    def show_message(self, msg):
        self.result_label.config(text=msg)
        self.image_label.config(image=None)
        self.image_label.image = None

    #Utilities
    def safe_get_json(self, url):
        try:
            r = self.session.get(url, timeout=10)
            r.raise_for_status()
            return r.json()
        except Exception as e:
            print(f"[Error] {e}")
            return None
        
    def get_cached_image(self, url, size=(223,310)):
        if url in self.image_cache:
            return self.image_cache[url]
        try:
            r = self.session.get(url, timeout=10)
            img = Image.open(BytesIO(r.content)).resize(size)
            img_tk = ImageTk.PhotoImage(img)
            self.image_cache[url] = img_tk
            return img_tk
        except Exception as e:
            print(f"[Error loading the image] {e}")
            return None

class DeckTab:
    #Tab to import deck
    def __init__(self, parent):
        self.frame = ttk.Frame(parent)
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": "MTGApp/1.0"})
        self.image_cache = {}

        #Deck info
        self.cards = []
        self.current_index = 0
        self.thumbnails = []
        self.filtered_cards = []

        self.build_ui()

    #UI
    def build_ui(self):
        #Vertical Scroll
        self.scroll_canvas = tk.Canvas(self.frame)
        self.scrollbar_vertical = ttk.Scrollbar(self.frame, orient="vertical", command=self.scroll_canvas.yview)
        self.scrollable_frame = ttk.Frame(self.scroll_canvas)

        self.scrollable_frame.bind(
            "<Configure>",
            lambda e: self.scroll_canvas.configure(scrollregion=self.scroll_canvas.bbox("all"))
        )

        self.scroll_canvas.create_window((0, 0), window=self.scrollable_frame, anchor="nw")
        self.scroll_canvas.configure(yscrollcommand=self.scrollbar_vertical.set)
        self.scroll_canvas.pack(side="left", fill="both", expand=True)
        self.scrollbar_vertical.pack(side="right", fill="y")

        #Widgets inside the scroll
        title = tk.Label(self.scrollable_frame, text="Import deck", font=("Arial", 14, "bold"))
        title.pack(pady=10)       

        ttk.Button(self.scrollable_frame, text="Load Deck", command=self.threaded_load_deck).pack(pady=5)

        #Summary of cards
        deck_frame = ttk.Frame(self.scrollable_frame)
        deck_frame.pack(pady=10, fill="x")

        self.deck_input = tk.Text(deck_frame, height=15, width=60)
        self.deck_input.pack(side="left", padx=(0,10))

        self.type_summary_label = tk.Label(deck_frame, text="", justify="left", anchor="n")
        self.type_summary_label.pack(side="left")

        #Navegation buttons
        nav_frame = ttk.Frame(self.scrollable_frame)
        nav_frame.pack(pady=5)
        ttk.Button(nav_frame, text="⬅️ Previous", command=self.show_prev_card).pack(side="left", padx=5)
        ttk.Button(nav_frame, text="➡️ Next", command=self.show_next_card).pack(side="left", padx=5)
        ttk.Button(nav_frame, text="🎲 Random", command=self.show_random_card).pack(side="left", padx=5)

        #Type buttons
        filter_frame = ttk.Frame(self.scrollable_frame)
        filter_frame.pack(pady=5)

        types = ["Creature", "Instant", "Sorcery", "Land", "Artifact", "Enchantment", "Planeswalker"]

        ttk.Button(filter_frame, text="Show All", command=lambda: self.apply_filter(None)).pack(side="left", padx=3)
        for t in types:
            ttk.Button(filter_frame, text=t, command=lambda tipo=t: self.apply_filter(tipo)).pack(side="left", padx=3)

        #Status and progress        
        self.status_label = tk.Label(self.scrollable_frame, text="", fg="gray")
        self.status_label.pack()

        self.progress_label = tk.Label(self.scrollable_frame, text="", fg="gray")
        self.progress_label.pack()

        #Result of the main card
        self.result_label = tk.Label(self.scrollable_frame, text="", wraplength=400, justify="left")
        self.result_label.pack(pady=10)

        self.image_label = tk.Label(self.scrollable_frame)
        self.image_label.pack()

        #Gallery of cards
        gallery_frame = ttk.Frame(self.scrollable_frame)
        gallery_frame.pack(fill="x", pady=10)

        self.canvas_gallery = tk.Canvas(gallery_frame, height=80)
        self.scrollbar_gallery = ttk.Scrollbar(gallery_frame, orient="horizontal", command=self.canvas_gallery.xview)
        self.scrollable_gallery = ttk.Frame(self.canvas_gallery)

        self.scrollable_gallery.bind("<Configure>", lambda e: self.canvas_gallery.configure(scrollregion=self.canvas_gallery.bbox("all")))

        self.canvas_gallery.create_window((0,0), window=self.scrollable_gallery, anchor="nw")
        self.canvas_gallery.configure(xscrollcommand=self.scrollbar_gallery.set)

        self.canvas_gallery.pack(side="top", fill="x", expand=True)
        self.scrollbar_gallery.pack(side="bottom", fill="x")

        #Scroll with mousewheel
        self.scroll_canvas.bind_all("<MouseWheel>", lambda e: self.scroll_canvas.yview_scroll(int(-1*(e.delta/120)), "units"))
        self.scroll_canvas.bind_all("<Button-4>", lambda e: self.scroll_canvas.yview_scroll(-1, "units"))
        self.scroll_canvas.bind_all("<Button-5>", lambda e: self.scroll_canvas.yview_scroll(1, "units"))      

    #Functions
    def threaded_load_deck(self):
        threading.Thread(target=self.load_deck, daemon=True).start()

    def load_deck(self):
        self.set_status("Loading deck...")
        self.cards.clear()

        text = self.deck_input.get("1.0", tk.END).strip()
        parsed = self.parse_deck(text)
        if not parsed:
            messagebox.showerror("Error", "Detected 0 cards")
            self.set_status("")
            return
        
        for name, quantity in parsed:
            card_data = self.fetch_card(name)
            if card_data:
                for _ in range(quantity):
                    self.cards.append(card_data)

        if not self.cards:
            messagebox.showerror("Error", "Cannot obtain any cards")
            self.set_status("")
            return
        
        self.current_index = 0
        self.show_card(self.cards[self.current_index])
        self.update_progress()
        self.load_thumbnails()
        self.generate_type_summary()
        self.set_status(f"Deck loaded with {len(self.cards)} cards")

    def parse_deck(self, text):
        result = []
        for line in text.splitlines():
            line = line.strip()
            if not line: 
                continue
            parts = line.split(" ", 1)
            if len(parts) == 2 and parts[0].isdigit():
                qty = int(parts[0])
                name = parts[1].strip()
                result.append((name, qty))
        
        return result
    
    def fetch_card(self, name):
        url = f"https://api.scryfall.com/cards/named?fuzzy={name}"
        try:
            r = self.session.get(url, timeout=10)
            if r.status_code == 200:
                return r.json()
            else:
                print(f"[Find nothing] {name}")
                return None
        except Exception as e:
            print(f"[Error searching {name}] {e}")
            return None
        
    def show_card(self, card):
        name = card.get("name", "Without name")
        mana = card.get("mana_cost", "")
        type_line = card.get("type_line", "")
        text = card.get("oracle_text", "Without text")

        info = f"{name} {mana}\n{type_line}\n\n{text}"
        self.result_label.config(text=info)

        image_url = card.get("image_uris", {}).get("normal")
        if not image_url:
            self.image_label.config(image=None)
            self.image_label.image = None
            return
        
        img_tk = self.get_cached_image(image_url)
        self.image_label.config(image=img_tk)
        self.image_label.image = img_tk

    def load_thumbnails(self):
        for widget in self.scrollable_gallery.winfo_children():
            widget.destroy()
        self.thumbnails.clear()

        list = self.filtered_cards if self.filtered_cards else self.cards

        for idx, card in enumerate(list):
            image_url = card.get("image_uris", {}).get("small")
            if not image_url:
                continue
            img_tk = self.get_cached_image(image_url, size=(50,70))
            if not img_tk:
                continue
            self.thumbnails.append(img_tk)
            btn = tk.Button(self.scrollable_gallery, image=img_tk, command=lambda i=idx: self.select_card(i))
            btn.pack(side="left", padx=5, pady=5)

    def apply_filter(self, type=None):
        if type is None:
            self.filtered_cards = self.cards[:]
        else:
            type = type.lower()
            self.filtered_cards = [c for c in self.cards if type in c.get("type_line", "").lower()]

        if not self.filtered_cards:
            self.result_label.config(text="Found 0 cards of this type")
            self.image_label.config(image=None)
            self.image_label.image = None
            self.progress_label.config(text="0 cards")
            self.load_thumbnails()
            return
        
        self.current_index = 0
        self.show_card(self.filtered_cards[self.current_index])
        self.update_progress()
        self.load_thumbnails()
        self.generate_type_summary(self.filtered_cards)

    def generate_type_summary(self, cards=None):
        cards = cards if cards is not None else self.cards
        if not cards:
            self.type_summary_label.config(text="")
            return
        
        types_cards = {
            "Creature": 0,
            "Instant": 0,
            "Sorcery": 0,
            "Land": 0,
            "Artifact": 0,
            "Enchantment": 0,
            "Planeswalker": 0}
        
        for card in cards:
            type_line = card.get("type_line", "").lower()
            for t in types_cards:
                if t.lower() in type_line:
                    types_cards[t] += 1

        summary = "Number of types of cards:\n"
        for t, count in types_cards.items():
            if count > 0:
                summary += f"{t}: {count}\n"

        self.type_summary_label.config(text=summary)

    #Navegation
    def show_prev_card(self):
        list = self.filtered_cards if self.filtered_cards else self.cards
        if not list:
            return
        self.current_index = (self.current_index - 1) % len(list)
        self.show_card(list[self.current_index])
        self.update_progress()

    def show_next_card(self):
        list = self.filtered_cards if self.filtered_cards else self.cards
        if not list:
            return
        self.current_index = (self.current_index + 1) % len(list)
        self.show_card(list[self.current_index])
        self.update_progress()

    def show_random_card(self):  
        list = self.filtered_cards if self.filtered_cards else self.cards     
        import random
        if not list:
            return
        self.current_index = random.randint(0, len(list) - 1)
        self.show_card(list[self.current_index])
        self.update_progress()

    def select_card(self, index):
        list = self.filtered_cards if self.filtered_cards else self.cards     
        self.current_index = index
        self.show_card(list[self.current_index])
        self.update_progress()

    def update_progress(self):   
        list = self.filtered_cards if self.filtered_cards else self.cards          
        if not list:
            self.progress_label.config(text="")
            return
        self.progress_label.config(
            text=f"Card {self.current_index + 1} of {len(list)}"
        )

    #Utilities
    def set_status(self, msg):
        self.status_label.config(text=msg)
        self.frame.update_idletasks()

    def get_cached_image(self, url, size=(223, 310)):
        if url in self.image_cache:
            return self.image_cache[url]
        try:
            r = self.session.get(url, timeout=10)
            img = Image.open(BytesIO(r.content)).resize(size)
            img_tk = ImageTk.PhotoImage(img)
            self.image_cache[url] = img_tk
            return img_tk
        except Exception as e:
            print(f"[Image Error] {e}")
            return None

class CreateDeckTab:
    #Tab to search cards
    def __init__(self, parent):
        self.frame = ttk.Frame(parent)
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": "MITGApp/1.0"})
        self.image_cache = {}
        self.build_ui()

    #UI of this part
    def build_ui(self):
        title = tk.Label(self.frame, text="🔍 Search card", font=("Arial", 14, "bold"))
        title.pack(pady=10)

        #Input text with autocomplete
        self.entry = tk.Entry(self.frame, width=50)
        self.entry.pack(pady=5)
        self.entry.bind("<KeyRelease>", self.on_key_release)

        #Listbox for autocomplete
        self.suggestions = tk.Listbox(self.frame, width=50, height=5)
        self.suggestions.pack()
        self.suggestions.bind("<<ListboxSelect>>", self.use_suggestions)

        #Main buttons
        btn_frame = ttk.Frame(self.frame)
        btn_frame.pack(pady=10)
        ttk.Button(btn_frame, text="Search", command=self.threaded_search).pack(side="left", padx=5)      

        #Result of text and images
        self.result_label = tk.Label(self.frame, text="", wraplength=400, justify="left")
        self.result_label.pack(pady=10)
        self.image_label = tk.Label(self.frame)
        self.image_label.pack()

    #Events
    def on_key_release(self, event):
        text = self.entry.get().strip()
        if not text:
            self.suggestions.delete(0, tk.END)
            return
        threading.Thread(target=self.autocomplete, args=(text,), daemon=True).start()

    def use_suggestions(self, event):
        selection = self.suggestions.curselection()
        if not selection:
            return
        value = self.suggestions.get(selection[0])
        self.entry.delete(0, tk.END)
        self.entry.insert(0, value)
        self.suggestions.delete(0, tk.END)
        self.threaded_search()

    #Functions
    def threaded_search(self):
        threading.Thread(target=self.search_card, daemon=True).start()   

    def autocomplete(self, text):
        url = f"https://api.scryfall.com/cards/autocomplete?q={text}"
        data = self.safe_get_json(url)
        if not data or data.get("object") == "error":
            return
        self.suggestions.delete(0, tk.END)
        for name in data.get("data", []):
            self.suggestions.insert(tk.END, name)

    def search_card(self):
        name = self.entry.get().strip()
        if not name:
            self.show_message("Please insert the name of the card")
            return
        
        url = f"https://api.scryfall.com/cards/named?fuzzy={name}"
        data = self.safe_get_json(url)
        if not data or data.get("object") == "error":
            self.show_message(f"Couldn't find the card with name: {name}")
            return
        
        self.display_card(data)   

    #Show results
    def display_card(self, data):
        text = f"{data['name']} ({data.get('mana_cost', '')})\n{data['type_line']}\n\n{data.get('oracle_text', '')}"
        self.result_label.config(text=text)

        image_url = data.get("image_uris", {}).get("normal")
        if not image_url:
            self.image_label.config(image=None)
            self.image_label.image = None
            return
        
        img_tk = self.get_cached_image(image_url)
        self.image_label.config(image=img_tk)
        self.image_label.image = ImageTk

    def show_message(self, msg):
        self.result_label.config(text=msg)
        self.image_label.config(image=None)
        self.image_label.image = None

    #Utilities
    def safe_get_json(self, url):
        try:
            r = self.session.get(url, timeout=10)
            r.raise_for_status()
            return r.json()
        except Exception as e:
            print(f"[Error] {e}")
            return None
        
    def get_cached_image(self, url, size=(223,310)):
        if url in self.image_cache:
            return self.image_cache[url]
        try:
            r = self.session.get(url, timeout=10)
            img = Image.open(BytesIO(r.content)).resize(size)
            img_tk = ImageTk.PhotoImage(img)
            self.image_cache[url] = img_tk
            return img_tk
        except Exception as e:
            print(f"[Error loading the image] {e}")
            return None


def main():
    root = tk.Tk()
    app = MTGapp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
