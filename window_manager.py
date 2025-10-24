import win32gui
import win32con
import win32process
import win32api
from ctypes import windll, byref, c_int, Structure, POINTER, sizeof
from ctypes.wintypes import RECT, HWND, DWORD, UINT
import time
from typing import List, Dict, Tuple, Optional
import psutil


# Win32 Constants
SWP_NOACTIVATE = 0x0010
SWP_NOZORDER = 0x0004
SWP_NOSENDMSG = 0x0400
SWP_NOOWNERZORDER = 0x0200
SWP_FRAMECHANGED = 0x0020
SWP_NOMOVE = 0x0002
SWP_NOSIZE = 0x0001

GWL_STYLE = -16
GWL_EXSTYLE = -20

WS_THICKFRAME = 0x00040000
WS_MAXIMIZEBOX = 0x00010000

# DWM Constants
DWMWA_NCRENDERING_POLICY = 2
DWMNCRP_DISABLED = 1
DWMNCRP_ENABLED = 2


class WindowManager:
    """Manages Roblox window resizing and arrangement"""
    
    def __init__(self, config_manager):
        """Initialize window manager with config"""
        self.config = config_manager
        self.ui_settings = {}
        
        # Initialize with defaults, will be updated when config is loaded
        self.fixed_width, self.fixed_height = 150, 150
        self.windows_per_row = 10
        self.sort_windows = False
        self.old_sort = False
        
        print(f"[WINDOW] WindowManager initialized with defaults")
    
    def update_config(self):
        """Update settings from loaded config"""
        self.ui_settings = self.config.config.get('ui_settings', {})
        
        # Parse fixed_size from config
        self.fixed_width, self.fixed_height = self._parse_fixed_size()
        self.windows_per_row = self.ui_settings.get('windows_per_rows', 10)
        self.sort_windows = self.ui_settings.get('sort_windows', False)
        self.old_sort = self.ui_settings.get('old_sort', False)
        
        print(f"[WINDOW] Config updated: {self.fixed_width}x{self.fixed_height}, {self.windows_per_row} per row")
        print(f"[WINDOW] Sort settings: sort_windows={self.sort_windows}, old_sort={self.old_sort}")
    
    def _parse_fixed_size(self) -> Tuple[int, int]:
        """Parse fixed_size from config (e.g., '150x150' -> (150, 150))"""
        fixed_size = self.ui_settings.get('fixed_size', '150x150')
        
        if isinstance(fixed_size, str):
            try:
                parts = fixed_size.lower().split('x')
                if len(parts) == 2:
                    width = int(parts[0])
                    height = int(parts[1])
                    return width, height
            except ValueError:
                pass
        
        # Default fallback
        return 150, 150
    
    def get_roblox_windows(self) -> List[Dict]:
        """Get all Roblox windows with their info"""
        windows = []
        
        def enum_callback(hwnd, results):
            if win32gui.IsWindowVisible(hwnd):
                try:
                    _, pid = win32process.GetWindowThreadProcessId(hwnd)
                    
                    # Check if it's a Roblox process
                    try:
                        proc = psutil.Process(pid)
                        proc_name = proc.name().lower()
                        
                        if 'roblox' in proc_name and 'crash' not in proc_name:
                            title = win32gui.GetWindowText(hwnd)
                            rect = win32gui.GetWindowRect(hwnd)
                            
                            windows.append({
                                'hwnd': hwnd,
                                'pid': pid,
                                'title': title,
                                'x': rect[0],
                                'y': rect[1],
                                'width': rect[2] - rect[0],
                                'height': rect[3] - rect[1],
                                'proc_name': proc_name
                            })
                    except (psutil.NoSuchProcess, psutil.AccessDenied):
                        pass
                        
                except Exception:
                    pass
            return True
        
        win32gui.EnumWindows(enum_callback, None)
        return windows
    
    def force_resize_window(self, hwnd: int, width: int, height: int) -> bool:
        """
        Force resize window using multi-method approach
        Returns True if any method succeeds
        """
        
        # Get current position
        try:
            rect = win32gui.GetWindowRect(hwnd)
            x, y = rect[0], rect[1]
        except Exception:
            return False
        
        success = False
        
        # Method 1: Direct SetWindowPos with SWP_NOSENDMSG
        if self._resize_method_1(hwnd, x, y, width, height):
            print(f"[WINDOW] Method 1 (SWP_NOSENDMSG) succeeded for HWND {hwnd}")
            success = True
        
        # Method 2: Modify window style temporarily
        elif self._resize_method_2(hwnd, x, y, width, height):
            print(f"[WINDOW] Method 2 (Style modification) succeeded for HWND {hwnd}")
            success = True
        
        # Method 3: DWM API manipulation
        elif self._resize_method_3(hwnd, x, y, width, height):
            print(f"[WINDOW] Method 3 (DWM API) succeeded for HWND {hwnd}")
            success = True
        
        # Method 4: Incremental resizing
        elif self._resize_method_4(hwnd, x, y, width, height):
            print(f"[WINDOW] Method 4 (Incremental) succeeded for HWND {hwnd}")
            success = True
        
        if not success:
            print(f"[WINDOW] Warning: All resize methods failed for HWND {hwnd}")
        
        return success
    
    def _resize_method_1(self, hwnd: int, x: int, y: int, width: int, height: int) -> bool:
        """Method 1: Direct SetWindowPos with SWP_NOSENDMSG"""
        try:
            flags = SWP_NOACTIVATE | SWP_NOZORDER | SWP_NOSENDMSG | SWP_NOOWNERZORDER
            result = win32gui.SetWindowPos(hwnd, None, x, y, width, height, flags)
            
            # Verify resize
            time.sleep(0.1)
            rect = win32gui.GetWindowRect(hwnd)
            actual_width = rect[2] - rect[0]
            actual_height = rect[3] - rect[1]
            
            # Allow tolerance for window borders
            if abs(actual_width - width) < 20 and abs(actual_height - height) < 20:
                return True
        except Exception:
            pass
        
        return False
    
    def _resize_method_2(self, hwnd: int, x: int, y: int, width: int, height: int) -> bool:
        """Method 2: Modify window style to remove size constraints"""
        try:
            # Get current style
            original_style = win32gui.GetWindowLong(hwnd, GWL_STYLE)
            
            # Remove WS_THICKFRAME and WS_MAXIMIZEBOX
            new_style = original_style & ~(WS_THICKFRAME | WS_MAXIMIZEBOX)
            
            # Apply new style
            win32gui.SetWindowLong(hwnd, GWL_STYLE, new_style)
            win32gui.SetWindowPos(hwnd, None, 0, 0, 0, 0, 
                                SWP_NOACTIVATE | SWP_NOZORDER | SWP_NOMOVE | 
                                SWP_NOSIZE | SWP_FRAMECHANGED)
            
            time.sleep(0.05)
            
            # Resize
            flags = SWP_NOACTIVATE | SWP_NOZORDER | SWP_NOSENDMSG
            win32gui.SetWindowPos(hwnd, None, x, y, width, height, flags)
            
            time.sleep(0.05)
            
            # Restore original style
            win32gui.SetWindowLong(hwnd, GWL_STYLE, original_style)
            win32gui.SetWindowPos(hwnd, None, 0, 0, 0, 0, 
                                SWP_NOACTIVATE | SWP_NOZORDER | SWP_NOMOVE | 
                                SWP_NOSIZE | SWP_FRAMECHANGED)
            
            # Verify
            time.sleep(0.1)
            rect = win32gui.GetWindowRect(hwnd)
            actual_width = rect[2] - rect[0]
            actual_height = rect[3] - rect[1]
            
            if abs(actual_width - width) < 20 and abs(actual_height - height) < 20:
                return True
                
        except Exception:
            pass
        
        return False
    
    def _resize_method_3(self, hwnd: int, x: int, y: int, width: int, height: int) -> bool:
        """Method 3: Use DWM API to manipulate window rendering"""
        try:
            # Try to disable DWM rendering temporarily
            dwmapi = windll.dwmapi
            
            # Disable non-client area rendering
            policy = c_int(DWMNCRP_DISABLED)
            dwmapi.DwmSetWindowAttribute(hwnd, DWMWA_NCRENDERING_POLICY, 
                                        byref(policy), sizeof(policy))
            
            time.sleep(0.05)
            
            # Apply resize
            flags = SWP_NOACTIVATE | SWP_NOZORDER | SWP_NOSENDMSG
            win32gui.SetWindowPos(hwnd, None, x, y, width, height, flags)
            
            time.sleep(0.05)
            
            # Re-enable rendering
            policy = c_int(DWMNCRP_ENABLED)
            dwmapi.DwmSetWindowAttribute(hwnd, DWMWA_NCRENDERING_POLICY, 
                                        byref(policy), sizeof(policy))
            
            # Verify
            time.sleep(0.1)
            rect = win32gui.GetWindowRect(hwnd)
            actual_width = rect[2] - rect[0]
            actual_height = rect[3] - rect[1]
            
            if abs(actual_width - width) < 20 and abs(actual_height - height) < 20:
                return True
                
        except Exception:
            pass
        
        return False
    
    def _resize_method_4(self, hwnd: int, x: int, y: int, width: int, height: int) -> bool:
        """Method 4: Incremental resizing (640→480→320→240→150)"""
        try:
            # Get current size
            rect = win32gui.GetWindowRect(hwnd)
            current_w = rect[2] - rect[0]
            current_h = rect[3] - rect[1]
            
            # Define size steps
            steps = []
            if current_w > 480 or current_h > 480:
                steps.append((480, 480))
            if current_w > 320 or current_h > 320:
                steps.append((320, 320))
            if current_w > 240 or current_h > 240:
                steps.append((240, 240))
            steps.append((width, height))
            
            # Apply each step
            flags = SWP_NOACTIVATE | SWP_NOZORDER | SWP_NOSENDMSG
            
            for step_w, step_h in steps:
                win32gui.SetWindowPos(hwnd, None, x, y, step_w, step_h, flags)
                time.sleep(0.1)
            
            # Verify final size
            time.sleep(0.1)
            rect = win32gui.GetWindowRect(hwnd)
            actual_width = rect[2] - rect[0]
            actual_height = rect[3] - rect[1]
            
            if abs(actual_width - width) < 20 and abs(actual_height - height) < 20:
                return True
                
        except Exception:
            pass
        
        return False
    
    def set_fixed_size(self, account_pids: Dict[str, int], width: int = None, height: int = None) -> int:
        """
        Set all Roblox windows to fixed size
        Returns number of windows successfully resized
        """
        if width is None:
            width = self.fixed_width
        if height is None:
            height = self.fixed_height
        
        print(f"[WINDOW] Setting fixed size {width}x{height} for all Roblox windows...")
        
        windows = self.get_roblox_windows()
        success_count = 0
        
        for window in windows:
            hwnd = window['hwnd']
            pid = window['pid']
            title = window['title'] or 'Untitled'
            
            print(f"[WINDOW] Resizing window '{title}' (PID: {pid})...")
            
            if self.force_resize_window(hwnd, width, height):
                success_count += 1
                print(f"[WINDOW] Success: Resized '{title}' to {width}x{height}")
            else:
                print(f"[WINDOW] Failed: Could not resize '{title}'")
        
        print(f"[WINDOW] Successfully resized {success_count}/{len(windows)} windows")
        return success_count
    
    def arrange_windows_grid(self, account_pids: Dict[str, int]) -> int:
        """
        Arrange all Roblox windows in a grid layout
        Returns number of windows arranged
        """
        print(f"[WINDOW] Arranging windows in grid ({self.windows_per_row} per row)...")
        
        windows = self.get_roblox_windows()
        
        if not windows:
            print("[WINDOW] No Roblox windows found")
            return 0
        
        # Sort windows if enabled
        if self.sort_windows:
            if self.old_sort:
                # Old sort: by PID (launch order)
                windows.sort(key=lambda w: w['pid'])
                print(f"[WINDOW] Sorted {len(windows)} windows by PID (old sort)")
            else:
                # New sort: alphabetically by title
                windows.sort(key=lambda w: w['title'].lower())
                print(f"[WINDOW] Sorted {len(windows)} windows alphabetically (new sort)")
        
        # Calculate grid layout
        padding = 5
        start_x = 0
        start_y = 0
        
        success_count = 0
        
        for i, window in enumerate(windows):
            hwnd = window['hwnd']
            title = window['title'] or 'Untitled'
            
            # Calculate grid position
            row = i // self.windows_per_row
            col = i % self.windows_per_row
            
            x = start_x + col * (self.fixed_width + padding)
            y = start_y + row * (self.fixed_height + padding)
            
            print(f"[WINDOW] Moving '{title}' to position ({x}, {y})...")
            
            # Resize and move
            if self.force_resize_window(hwnd, self.fixed_width, self.fixed_height):
                try:
                    # Move to grid position
                    flags = SWP_NOACTIVATE | SWP_NOZORDER | SWP_NOSIZE
                    win32gui.SetWindowPos(hwnd, None, x, y, 0, 0, flags)
                    success_count += 1
                    print(f"[WINDOW] Success: Arranged '{title}' at grid [{row},{col}]")
                except Exception as e:
                    print(f"[WINDOW] Failed: Could not move '{title}': {e}")
            else:
                print(f"[WINDOW] Failed: Could not resize '{title}'")
        
        print(f"[WINDOW] Successfully arranged {success_count}/{len(windows)} windows")
        return success_count
    
    def restore_all_windows(self) -> int:
        """
        Restore all Roblox windows to default size (800x600)
        Returns number of windows restored
        """
        print("[WINDOW] Restoring all Roblox windows to default size...")
        
        windows = self.get_roblox_windows()
        success_count = 0
        
        default_width = 800
        default_height = 600
        
        for window in windows:
            hwnd = window['hwnd']
            title = window['title'] or 'Untitled'
            
            try:
                # Get current position
                rect = win32gui.GetWindowRect(hwnd)
                x, y = rect[0], rect[1]
                
                # Restore size
                flags = SWP_NOACTIVATE | SWP_NOZORDER
                win32gui.SetWindowPos(hwnd, None, x, y, default_width, default_height, flags)
                
                success_count += 1
                print(f"[WINDOW] Success: Restored '{title}' to {default_width}x{default_height}")
                
            except Exception as e:
                print(f"[WINDOW] Failed: Could not restore '{title}': {e}")
        
        print(f"[WINDOW] Restored {success_count}/{len(windows)} windows")
        return success_count
    
    def force_minimum_size(self) -> int:
        """
        Force all windows to absolute minimum size (100x100)
        Returns number of windows resized
        """
        print("[WINDOW] Forcing absolute minimum size (100x100)...")
        return self.set_fixed_size({}, 100, 100)
    
    def get_window_info(self) -> List[Dict]:
        """Get detailed info about all Roblox windows"""
        windows = self.get_roblox_windows()
        
        print(f"\n[WINDOW] Found {len(windows)} Roblox windows:")
        for i, window in enumerate(windows, 1):
            print(f"  [{i}] '{window['title']}' (PID: {window['pid']})")
            print(f"      Position: ({window['x']}, {window['y']})")
            print(f"      Size: {window['width']}x{window['height']}")
            print(f"      Process: {window['proc_name']}")
        
        return windows

