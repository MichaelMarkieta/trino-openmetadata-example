FROM apache/hop:2.19.0@sha256:5f285c86523439ab3859f1b75e1fab1b4d7d958daa0349e609ef45be403a854d
USER root
ADD --checksum=sha256:518062369fdfa937b35f11aa45276daa31cccaaad3c8c05eb51e674e23a419e3 https://repo.maven.apache.org/maven2/io/trino/trino-jdbc/483/trino-jdbc-483.jar /opt/hop/lib/jdbc/trino-jdbc-483.jar
RUN chmod 644 /opt/hop/lib/jdbc/trino-jdbc-483.jar
USER hop
