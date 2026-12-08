FROM postgres:17.12-bookworm

COPY replica-entrypoint.sh /usr/local/bin/replica-entrypoint.sh
RUN chmod 755 /usr/local/bin/replica-entrypoint.sh

ENTRYPOINT ["replica-entrypoint.sh"]
CMD ["postgres"]
