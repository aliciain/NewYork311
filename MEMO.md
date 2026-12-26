# NYC 311 Service Requests (2025): How Long Do Tickets Take to Close?

![Dashboard overview](images/dashboard.png)

**Question.** Which problem types, boroughs, and months have the slowest resolution times, and how much of the difference between boroughs is real versus an effect of which complaints each borough receives?

**Data and method.** 3.66M NYC 311 service requests created January to December 2025 (NYC Open Data), pulled with Python in monthly chunks with retry handling. Cleaning in pandas: duplicate removal, date validation, standardized categories, and "Unspecified" boroughs relabeled UNKNOWN, with every step logged. Medians were computed in SQL (CTEs, window functions) and in Power BI (DAX). *Resolution time* is hours from creation to closure. Open tickets (1.48%) are excluded from resolution calculations, as are extreme cases above the 99.9th percentile. Medians are used to reduce the influence of a small proportion of tickets with large resolution times have on the data.

## Key findings

1. **Problem type is the biggest driver of resolution time.** Among the ten most common complaint types, the median ranges from under 1 hour (Noise - Street/Sidewalk, 0.9 h) to 254.4 hours, about 10.6 days (Unsanitary Condition). Plumbing (194.9 h) and Heat/Hot Water (39.4 h) are also slow. Blocked Driveway, Illegal Parking, and both noise categories close in about 1 to 2 hours. Half of all closed tickets close within 6.59 hours.
2. **Borough rankings are largely a complaint-mix effect.** Staten Island has the highest overall median (about 15 h) and Queens the lowest (about 4 h), but Staten Island also has the fewest requests (about 134K, versus roughly 725K to 1.08M elsewhere). In a like-for-like comparison on the five most common complaint types, Staten Island's medians were within about 14% of the citywide median for each type. The Bronx was slower than the city on four of the five (fastest on Heat/Hot Water). On the quick-closing types these gaps are under an hour, so the practical differences are small.
3. **Resolution time is seasonal.** The monthly median is highest in January (about 15 h) and December (about 13 h) and lowest in June (about 3.5 h). Winter-heavy, slow-to-close complaint types such as Heat/Hot Water are the leading hypothesis, but this has not been tested yet.

## Caveats

- **A closed ticket doesn't mean that the problem has been fixed.** Noise complaints show very low resolution times, which may reflect how agencies close tickets rather than how quickly problems are solved. The data shows only when a ticket was closed in the city's system.
- **This modeling is strictly descriptive.** The analysis does not explain why any differences exist in resolution time, merely that they do exist.
- **Exclusions.** Open tickets and extreme outliers are left out. Requests with no borough (2,608, about 0.07%) appear as UNKNOWN.
- **One year of data (2025),** so trends and seasonality could reflect 2025 specifically.

## What's Next?

- Test whether the seasonal pattern persists within a single problem type (for example, Heat/Hot Water only) to separate seasonality from complaint mix.
- Model log resolution time on borough, problem type, and month together (regression) to estimate borough effects after adjusting for mix.
- Use survival analysis (Kaplan-Meier) so still-open tickets inform the results instead of being dropped, and check open rate by month for bias.
- Break results down by agency and compare weekday and weekend filings by problem type.
- Examine the resolution description text to understand what "closed" means for fast-closing categories such as noise.
- Add earlier years (2020 to 2024) to see whether the patterns are stable.
- Add finer geography (community district or ZIP code) to look beyond borough averages.