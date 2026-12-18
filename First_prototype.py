
import tkinter as tk
from tkinter import filedialog
from PIL import Image, ImageTk
from collections import deque


class BoundaryDetector:

    def __init__(self, root):
        self.root = root
        self.root.title("Image Boundary Detection System")
        self.root.geometry("1200x750")
        self.root.configure(bg="#202020")

        self.image = None
        self.photo = None
        self.gray = None
        self.boundary = set()
        self.inside = set()

        # Main layout
        main = tk.Frame(root, bg="#202020")
        main.pack(fill="both", expand=True, padx=20, pady=20)

        # LEFT SIDE - Indicators
        left = tk.Frame(main, bg="#202020", width=200)
        left.pack(side="left", fill="y", padx=20)

        tk.Label(
            left, text="STATUS",
            font=("Arial", 18, "bold"),
            fg="white", bg="#202020"
        ).pack(pady=20)

        self.red_box = tk.Label(
            left, text="OUTSIDE",
            bg="#555555", fg="white",
            font=("Arial", 16, "bold"),
            width=15, height=4
        )
        self.red_box.pack(pady=30)

        self.green_box = tk.Label(
            left, text="INSIDE",
            bg="#555555", fg="white",
            font=("Arial", 16, "bold"),
            width=15, height=4
        )
        self.green_box.pack(pady=30)

        self.reading = tk.Label(
            left, text="Reading: False",
            bg="#202020", fg="white",
            font=("Arial", 14)
        )
        self.reading.pack(pady=30)

        # RIGHT SIDE - Image area
        right = tk.Frame(main, bg="#202020")
        right.pack(side="right", fill="both", expand=True)

        tk.Button(
            right,
            text="Upload Image",
            command=self.upload_image,
            font=("Arial", 13, "bold"),
            bg="#777777",
            fg="white"
        ).pack(pady=10)

        self.canvas = tk.Canvas(
            right,
            bg="#777777",
            highlightthickness=0
        )
        self.canvas.pack(fill="both", expand=True)

        self.canvas.bind("<Motion>", self.check_position)
        self.canvas.bind("<Leave>", self.mouse_leave)

    def upload_image(self):

        path = filedialog.askopenfilename(
            filetypes=[
                ("Image files", "*.png *.jpg *.jpeg *.bmp")
            ]
        )

        if not path:
            return

        img = Image.open(path).convert("RGB")

        # Resize image to fit canvas
        img.thumbnail((850, 620))

        self.image = img
        self.photo = ImageTk.PhotoImage(img)

        self.canvas.delete("all")

        self.x_offset = 20
        self.y_offset = 20

        self.canvas.create_image(
            self.x_offset,
            self.y_offset,
            anchor="nw",
            image=self.photo
        )

        self.detect_boundaries()

        self.reset_status()

    def detect_boundaries(self):

        width, height = self.image.size

        pixels = self.image.load()

        self.boundary = set()

        # Detect dark pixels
        for y in range(height):
            for x in range(width):

                r, g, b = pixels[x, y]

                brightness = (r + g + b) / 3

                if brightness < 65:
                    self.boundary.add((x, y))

        print("Detected dark pixels:", len(self.boundary))

    def check_position(self, event):

        if self.image is None:
            return

        x = event.x - self.x_offset
        y = event.y - self.y_offset

        width, height = self.image.size

        # Check if cursor is within image
        if not (0 <= x < width and 0 <= y < height):
            self.update_status(False)
            return

        # Check dark boundary with small tolerance
        tolerance = 3

        on_line = False

        for dx in range(-tolerance, tolerance + 1):
            for dy in range(-tolerance, tolerance + 1):

                if (x + dx, y + dy) in self.boundary:
                    on_line = True
                    break

            if on_line:
                break

        # Determine inside/outside using flood fill
        # This implementation treats dark pixels as boundary.
        # For a closed outline, flood fill identifies enclosed regions.

        if on_line:
            self.update_status(True)
        else:
            self.update_status(self.is_inside(x, y))

    def is_inside(self, x, y):

        width, height = self.image.size

        # Ray casting algorithm
        # Find crossings of dark boundary to the right
        crossings = 0

        for px in range(x + 1, width):
            found = False

            for dy in range(-1, 2):
                if (px, y + dy) in self.boundary:
                    found = True
                    break

            if found:
                crossings += 1

        return crossings % 2 == 1

    def update_status(self, inside):

        if inside:
            self.green_box.configure(
                bg="#00cc44",
                fg="white"
            )
            self.red_box.configure(
                bg="#555555"
            )
            self.reading.configure(
                text="Reading: True",
                fg="#00ff66"
            )

        else:
            self.red_box.configure(
                bg="#ff2222",
                fg="white"
            )
            self.green_box.configure(
                bg="#555555"
            )
            self.reading.configure(
                text="Reading: False",
                fg="#ff4444"
            )

    def reset_status(self):

        self.red_box.configure(bg="#555555")
        self.green_box.configure(bg="#555555")
        self.reading.configure(
            text="Reading: False",
            fg="white"
        )

    def mouse_leave(self, event):
        self.update_status(False)


root = tk.Tk()
app = BoundaryDetector(root)
root.mainloop()
