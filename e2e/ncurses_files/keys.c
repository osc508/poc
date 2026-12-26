/*
 * A menu in a window without keypad(), whose keys are logged as numbers.
 * Usage: keys LOG [TIMEOUT]. q quits, j moves down, Space ticks, s runs a shell.
 */
#include <curses.h>
#include <menu.h>
#include <stdlib.h>

int main(int argc, char **argv)
{
	FILE *log = fopen(argv[1], "w");
	ITEM *items[] = { NULL, NULL, NULL, NULL };
	MENU *menu;
	WINDOW *win;
	int key;

	initscr();
	cbreak();
	noecho();
	items[0] = new_item("One", "first");
	items[1] = new_item("Two", "second");
	items[2] = new_item("Three", "");
	item_opts_off(items[2], O_SELECTABLE);
	menu = new_menu(items);
	menu_opts_off(menu, O_ONEVALUE);
	win = newwin(8, 30, 2, 2);
	set_menu_win(menu, win);
	set_menu_sub(menu, derwin(win, 4, 20, 2, 1));
	mvwaddstr(win, 0, 1, "Numbers");
	refresh();
	post_menu(menu);
	wrefresh(win);
	wtimeout(win, argc > 2 ? atoi(argv[2]) : -1);
	while ((key = wgetch(win)) != 'q') {
		if (key == ERR)
			continue;
		fprintf(log, "%d ", key);
		if (key == 'j')
			menu_driver(menu, REQ_DOWN_ITEM);
		if (key == ' ')
			menu_driver(menu, REQ_TOGGLE_ITEM);
		if (key == 's') {
			endwin();
			system("true");
		}
		wrefresh(win);
	}
	fprintf(log, "%s", item_name(current_item(menu)));
	fclose(log);
	unpost_menu(menu);
	endwin();
	return 0;
}
