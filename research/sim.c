/* Snelle simulator voor het strategietoernooi (20-12-2026). Eén positie tegelijk per strategie.
   Signaal s[i] (-1/0/1) bij het SLOT van bar i -> instap op de open van bar i+1 (long op de vraagprijs = +spread).
   Stop/doel in ATR van bar i. Per bar eerst de stop, dan het doel (voorzichtig). Uitstap-signaal x[i]=1 of
   tegengesteld signaal (als opp=1) of max_hold bars -> uitstap op de open van de volgende bar. */
#include <math.h>
int simuleer(int n, const double *o, const double *h, const double *l, const double *c, const double *spr,
             const double *atr, const signed char *s, const signed char *x, double sl, double tp, int max_hold,
             int opp, int *t_in, int *t_uit, signed char *t_dir, double *t_r, int max_tr) {
    int k = 0, pos = 0, ib = 0; double e = 0, stop = 0, doel = 0, risk = 0;
    for (int i = 0; i < n - 1; i++) {
        if (pos) {
            double hi = pos == 1 ? h[i] : h[i] + spr[i], lo = pos == 1 ? l[i] : l[i] + spr[i];
            double px = NAN;
            if (i >= ib) {
                if ((pos == 1 && lo <= stop) || (pos == -1 && hi >= stop)) px = stop - pos * spr[i];
                else if (tp > 0 && ((pos == 1 && hi >= doel) || (pos == -1 && lo <= doel))) px = doel;
            }
            if (isnan(px) && (x[i] == 1 || (opp && s[i] == -pos) || i - ib + 1 >= max_hold))
                px = o[i + 1] + (pos == -1 ? spr[i + 1] : 0);
            if (!isnan(px)) {
                if (k < max_tr) { t_in[k] = ib; t_uit[k] = i; t_dir[k] = pos; t_r[k] = pos * (px - e) / risk; k++; }
                pos = 0;
                if (!(opp && s[i] == -t_dir[k - 1])) continue;   /* omkeren op hetzelfde signaal */
            }
        }
        if (!pos && s[i] != 0 && atr[i] > 0 && i + 1 < n) {
            pos = s[i]; ib = i + 1;
            e = o[i + 1] + (pos == 1 ? spr[i + 1] : 0);
            risk = sl * atr[i]; stop = e - pos * risk; doel = e + pos * tp * atr[i];
        }
    }
    return k;
}
