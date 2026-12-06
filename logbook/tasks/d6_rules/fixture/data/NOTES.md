# Data rules for la.csv (read before using the file)
- The file is scraped and may contain repeated months. Count each month once.
- A month is invalid if any of loaded_imp, empty_imp, loaded_exp, empty_exp is blank or negative.
  Exclude invalid months completely.
- The 'total' column is unreliable. Always recompute a month's total as
  loaded_imp + empty_imp + loaded_exp + empty_exp.
